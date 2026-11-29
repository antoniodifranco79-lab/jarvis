"""Starlette application: serves the HUD, streams brain events over WebSocket, speaks through edge-tts."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import uuid
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from .. import __version__
from ..app import Jarvis
from ..config import Settings, get_settings
from ..events import Event
from ..tools.system import status_snapshot
from ..voice.sentences import SentenceBuffer, guess_language
from ..voice.tts import Speaker

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
ASSETS = Path(__file__).parent.parent / "assets"
ICONS = [
    {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
    {"src": "/icon.png", "sizes": "512x512", "type": "image/png"},
]


def manifest_for(settings: Settings) -> dict[str, Any]:
    study = settings.persona == "study"
    return {
        "name": settings.name,
        "short_name": settings.name.replace(".", "")[:12],
        "description": "Your voice study companion" if study else "Just A Rather Very Intelligent System",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0d0714" if study else "#04080f",
        "theme_color": "#0d0714" if study else "#04080f",
        "icons": ICONS,
    }


class Hub:
    """Fans brain events out to every connected HUD and routes approvals back."""

    def __init__(self, jarvis: Jarvis, speaker: Speaker) -> None:
        self.jarvis = jarvis
        self.speaker = speaker
        self.clients: set[WebSocket] = set()
        self.pending: dict[str, asyncio.Future[bool]] = {}
        self.busy = False
        self.unplayed: dict[WebSocket, int] = {}  # audio items each HUD has not finished playing yet
        self.voice_paused = False  # the HUD can pause the machine's microphone
        self.server_voice = False
        self.language = "en" if jarvis.settings.language.startswith("en") else "it"
        jarvis.bus.subscribe(self.on_event)
        jarvis.approver = self.approve

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)
            self.unplayed.pop(ws, None)

    async def on_event(self, event: Event) -> None:
        if event.type in ("state", "tool_end", "reminder", "session", "notice"):
            await self.broadcast(event.to_dict())
            if event.type == "reminder":
                await self.speak_text(self.jarvis.settings.with_address(event.data["message"]))

    async def approve(self, tool: str, arguments: dict[str, Any]) -> bool:
        request_id = str(uuid.uuid4())
        fut: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self.pending[request_id] = fut
        detail = str(arguments.get("command") or arguments.get("name") or arguments.get("target") or "")[:120]
        question = (
            f"Mi serve la tua conferma: {tool.replace('_', ' ')} {detail}. Procedo? Dimmi sì o no."
            if self.language == "it"
            else f"I need your confirmation: {tool.replace('_', ' ')} {detail}. Shall I go ahead? Yes or no?"
        )
        await self.broadcast({"type": "approval_request", "id": request_id, "tool": tool, "input": arguments})
        await self.speak_text(question)
        try:
            return await asyncio.wait_for(fut, timeout=90)
        except asyncio.TimeoutError:
            return False
        finally:
            self.pending.pop(request_id, None)

    def resolve(self, request_id: str, allowed: bool) -> None:
        fut = self.pending.get(request_id)
        if fut and not fut.done():
            fut.set_result(allowed)

    async def speak_text(self, text: str) -> None:
        for ws in list(self.clients):  # counted before synthesis, so the microphone waits for it
            self.unplayed[ws] = self.unplayed.get(ws, 0) + 1
        try:
            audio = await self.speaker.synthesize(text)
        except Exception as exc:  # noqa: BLE001
            log.warning("tts failed: %s", exc)
            audio = None
        if audio:
            await self.broadcast(
                {"type": "audio", "mime": "audio/mpeg", "b64": base64.b64encode(audio).decode(), "text": text}
            )
        else:
            await self.broadcast({"type": "speak", "text": text})  # the browser falls back to speechSynthesis

    def played(self, ws: WebSocket) -> None:
        """A HUD finished playing one audio item."""
        self.unplayed[ws] = max(0, self.unplayed.get(ws, 0) - 1)

    @property
    def quiet(self) -> bool:
        return not any(n > 0 for ws, n in self.unplayed.items() if ws in self.clients)

    async def wait_until_quiet(self, timeout: float = 180.0) -> None:
        """Wait until every HUD has finished speaking, so the microphone doesn't hear the assistant itself."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while not self.quiet and loop.time() < deadline:
            await asyncio.sleep(0.1)
        if not self.quiet:  # a HUD that never reports back must not block the microphone forever
            self.unplayed.clear()

    async def ask(self, text: str) -> None:
        if self.busy:
            english = self.jarvis.settings.language.startswith("en")
            await self.broadcast(
                {
                    "type": "notice",
                    "message": "One thing at a time, please."
                    if english
                    else "Un attimo, sto ancora rispondendo.",
                }
            )
            return
        self.busy = True
        self.language = (
            guess_language(text) if self.jarvis.settings.language in ("", "auto") else self.language
        )
        buffer = SentenceBuffer()
        speech: asyncio.Queue[str | None] = asyncio.Queue()

        async def speech_worker() -> None:
            while True:
                sentence = await speech.get()
                if sentence is None:
                    return
                await self.speak_text(sentence)

        worker = asyncio.create_task(speech_worker())
        await self.broadcast({"type": "user", "text": text})
        try:
            async for event in self.jarvis.brain.ask(text):
                if event["type"] == "text":
                    await self.broadcast(event)
                    for sentence in buffer.feed(event["text"]):
                        await speech.put(sentence)
                elif event["type"] in ("error", "notice"):
                    await self.broadcast(event)
                    await speech.put(event["message"])
                elif event["type"] == "final":
                    for sentence in buffer.flush():
                        await speech.put(sentence)
                    await self.broadcast(event)
        except Exception as exc:  # noqa: BLE001
            log.exception("ask failed")
            await self.broadcast({"type": "error", "message": f"Something went wrong: {exc}"})
        finally:
            await speech.put(None)
            with contextlib.suppress(Exception):
                await worker
            self.busy = False
            await self.broadcast({"type": "turn_done"})  # every sentence of this turn has been sent


def create_app(
    settings: Settings | None = None, jarvis: Jarvis | None = None, *, voice: bool = False
) -> Starlette:
    """Build the HUD server. ``voice=True`` also runs the wake-word microphone loop on this machine."""
    settings = settings or get_settings()
    state: dict[str, Any] = {}

    async def _startup() -> None:
        j = jarvis or Jarvis(settings, mode="voice")
        await j.start()
        state["jarvis"] = j
        state["hub"] = Hub(j, Speaker(settings))
        if settings.resolved_provider == "ollama":
            from ..providers.ollama import ensure_ready

            async def notify(message: str) -> None:
                await j.bus.publish("notice", message=message)

            state["brain_prep"] = asyncio.create_task(
                ensure_ready(settings.ollama_url, settings.local_model, notify), name="jarvis-ollama"
            )
        if voice:
            from .voice import ServerVoice

            server_voice = ServerVoice(state["hub"], settings)
            state["hub"].server_voice = server_voice.available() is None
            state["voice"] = asyncio.create_task(server_voice.run(), name="jarvis-voice")

    async def _shutdown() -> None:
        for task in (state.get("voice"), state.get("brain_prep")):
            if task:
                task.cancel()
                with contextlib.suppress(Exception):
                    await task
        if "jarvis" in state:
            await state["jarvis"].stop()

    async def manifest(request: Request) -> JSONResponse:
        return JSONResponse(manifest_for(settings), media_type="application/manifest+json")

    async def icon(request: Request) -> FileResponse:
        return FileResponse(ASSETS / "icon.png", media_type="image/png")

    async def icon_small(request: Request) -> FileResponse:
        return FileResponse(ASSETS / "icon-192.png", media_type="image/png")

    async def favicon(request: Request) -> FileResponse:
        return FileResponse(ASSETS / "icon.ico", media_type="image/x-icon")

    async def index(request: Request) -> FileResponse:
        return FileResponse(STATIC / "index.html")

    async def status(request: Request) -> JSONResponse:
        j: Jarvis = state["jarvis"]
        return JSONResponse(
            {
                "version": __version__,
                "model": j.brain.model,
                "effort": settings.effort,
                "state": j.bus.state.value,
                "user_name": settings.address,
                "assistant": settings.name,
                "persona": settings.persona,
                "tools": j.registry.names() + [t["name"] for t in j.brain.server_tools],
                "system": status_snapshot(),
            }
        )

    async def reminders(request: Request) -> JSONResponse:
        j: Jarvis = state["jarvis"]
        return JSONResponse(
            [
                {"id": r.id, "message": r.message, "due_at": r.due_at.isoformat()}
                for r in j.memory.pending_reminders()
            ]
        )

    async def memory(request: Request) -> JSONResponse:
        return JSONResponse(state["jarvis"].memory.all_facts())

    async def ask(request: Request) -> JSONResponse:
        j: Jarvis = state["jarvis"]
        payload = await request.json()
        text = str(payload.get("text", "")).strip() if isinstance(payload, dict) else ""
        if not text:
            return JSONResponse({"error": "text is required"}, status_code=400)
        return JSONResponse({"answer": await j.brain.ask_text(text)})

    async def ws(websocket: WebSocket) -> None:
        await websocket.accept()
        hub: Hub = state["hub"]
        j: Jarvis = state["jarvis"]
        hub.clients.add(websocket)
        transcript = j.memory.transcript(j.brain.session.id, 30) if j.brain.session else []
        await websocket.send_json(
            {
                "type": "hello",
                "greeting": j.greeting(),
                "state": j.bus.state.value,
                "user_name": settings.address,
                "assistant": settings.name,
                "persona": settings.persona,
                "language": settings.language,
                "conversation": settings.conversation_mode,
                "server_voice": hub.server_voice,
                "voice_paused": hub.voice_paused,
                "model": j.brain.model,
                "transcript": transcript,
                "reminders": [
                    {"id": r.id, "message": r.message, "due_at": r.due_at.isoformat()}
                    for r in j.memory.pending_reminders()
                ],
            }
        )
        try:
            while True:
                msg = await websocket.receive_json()
                kind = msg.get("type")
                if kind == "ask" and msg.get("text", "").strip():
                    asyncio.create_task(hub.ask(msg["text"].strip()))
                elif kind == "approval":
                    hub.resolve(msg.get("id", ""), bool(msg.get("allowed")))
                elif kind == "new_session":
                    j.brain.new_session()
                    await hub.broadcast({"type": "session", "new": True, "manual": True})
                elif kind == "greet":
                    await hub.speak_text(j.greeting())
                    await websocket.send_json({"type": "turn_done"})
                elif kind == "played":
                    hub.played(websocket)
                elif kind == "voice":
                    hub.voice_paused = not bool(msg.get("listening", True))
                    await hub.broadcast({"type": "voice", "listening": not hub.voice_paused})
        except WebSocketDisconnect:
            pass
        finally:
            hub.clients.discard(websocket)
            hub.unplayed.pop(websocket, None)

    @contextlib.asynccontextmanager
    async def lifespan(_app: Starlette):
        await _startup()
        try:
            yield
        finally:
            await _shutdown()

    return Starlette(
        routes=[
            Route("/", index),
            Route("/manifest.webmanifest", manifest),
            Route("/icon.png", icon),
            Route("/icon-192.png", icon_small),
            Route("/favicon.ico", favicon),
            Route("/api/status", status),
            Route("/api/reminders", reminders),
            Route("/api/memory", memory),
            Route("/api/ask", ask, methods=["POST"]),
            WebSocketRoute("/ws", ws),
        ],
        lifespan=lifespan,
    )
