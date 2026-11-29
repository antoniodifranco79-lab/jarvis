"""Hands-free voice inside the HUD server: microphone on the machine, speech through the HUD.

Used by ``jarvis app`` and ``jarvis serve --voice``. Everything heard goes through ``Hub.ask`` so the
window shows the transcript and plays the answer.

Conversation mode (the default) needs no wake word: the assistant listens, answers, waits until the HUD
has finished speaking (so it never hears itself), and listens again. "Pausa" / "pause" puts it to sleep
until it is called by name; the HUD's orb can also pause and resume the microphone.
"""

from __future__ import annotations

import asyncio
import logging

from ..config import Settings
from ..events import State

log = logging.getLogger(__name__)


class ServerVoice:
    def __init__(self, hub, settings: Settings) -> None:
        self.hub = hub
        self.settings = settings
        self.jarvis = hub.jarvis
        self._wake = None
        self._transcriber = None
        self.awake = settings.conversation_mode

    def available(self) -> str | None:
        """None when the voice stack can be used, else the reason it can't."""
        try:
            import faster_whisper  # noqa: F401
            import sounddevice  # noqa: F401
        except ImportError as exc:
            return f"voice stack not installed ({exc.name}); pip install 'jarvis-ai[voice]'"
        return None

    async def _record(self, wait_seconds: float):
        from ..voice.audio import record_async

        return await record_async(
            max_seconds=self.settings.record_max_seconds,
            silence_seconds=self.settings.record_silence_seconds,
            device=self.settings.mic_device,
            wait_seconds=wait_seconds,
        )

    async def _ask(self, text: str) -> None:
        """Run a turn; if it stops to ask for approval, take the yes/no from the microphone too."""
        from ..voice.loop import YES

        turn = asyncio.create_task(self.hub.ask(text))
        while not turn.done():
            if self.hub.pending and self.hub.quiet and not self.hub.voice_paused:
                await self.jarvis.bus.set_state(State.LISTENING)
                answer, _ = await self._transcriber.transcribe_async(await self._record(wait_seconds=8.0))
                pending = list(self.hub.pending)
                if answer.strip() and pending:
                    allowed = bool(YES.search(answer))
                    await self.hub.broadcast({"type": "user", "text": answer.strip()})
                    self.hub.resolve(pending[0], allowed)
                continue
            await asyncio.sleep(0.2)
        await turn

    async def run(self) -> None:
        reason = self.available()
        if reason:
            log.warning("hands-free voice disabled: %s", reason)
            return
        from ..voice.audio import chime
        from ..voice.loop import GOODBYE
        from ..voice.stt import Transcriber
        from ..voice.wakeword import WakeWordListener, wake_names

        self._transcriber = Transcriber(self.settings)
        names = " / ".join(wake_names(self.settings)[:1])
        if self.settings.conversation_mode:
            log.info("hands-free voice on: conversation mode, just talk")
        else:
            log.info("hands-free voice on: say '%s'", names)
        failures = 0
        while True:
            try:
                if self.hub.voice_paused or self.hub.busy:
                    await asyncio.sleep(0.3)
                    continue
                await self.hub.wait_until_quiet()
                if self.awake:
                    await self.jarvis.bus.set_state(State.LISTENING)
                    audio = await self._record(wait_seconds=20.0)
                else:
                    await self.jarvis.bus.set_state(State.IDLE)
                    if self._wake is None:
                        self._wake = WakeWordListener(self.settings)
                    await self._wake.wait_async()
                    if self.hub.voice_paused:
                        continue
                    chime()
                    await self.jarvis.bus.set_state(State.LISTENING)
                    audio = await self._record(wait_seconds=6.0)
                    self.awake = self.settings.conversation_mode
                if self.hub.voice_paused:  # paused from the HUD while we were listening
                    continue
                if audio is None or getattr(audio, "size", 0) == 0:
                    if self.jarvis.bus.state == State.LISTENING:
                        await self.jarvis.bus.set_state(State.IDLE)
                    continue
                await self.jarvis.bus.set_state(State.TRANSCRIBING)
                text, _lang = await self._transcriber.transcribe_async(audio)
                text = text.strip()
                if not text:
                    await self.jarvis.bus.set_state(State.IDLE)
                    continue
                if self.settings.conversation_mode and GOODBYE.search(text):
                    self.awake = False
                    await self.hub.broadcast({"type": "user", "text": text})
                    await self.hub.speak_text(
                        "Mi metto in pausa: chiamami per nome quando vuoi."
                        if not self.settings.language.startswith("en")
                        else "I'll pause. Call my name when you need me."
                    )
                    continue
                await self._ask(text)
                failures = 0
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - a flaky microphone must not kill the server
                failures += 1
                log.warning("voice loop error (%s); retrying in %ds", exc, min(30, 2**failures))
                await self.jarvis.bus.publish("notice", message=f"Microphone trouble: {exc}")
                await asyncio.sleep(min(30, 2**failures))
