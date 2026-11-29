"""The hands-free loop: listen -> transcribe -> think -> speak, with reminders spoken when they fire and
spoken yes/no approval for dangerous actions.

Two ways to start talking:
- conversation mode (default): no wake word at all - you just talk, and after every answer the assistant
  listens again. Say "basta così" / "pausa" and it sleeps until you call it by name.
- wake-word mode: "Hey Jarvis" (or the assistant's name), then a short follow-up window."""

from __future__ import annotations

import asyncio
import logging
import re

from ..app import Jarvis
from ..events import Event, State
from .audio import chime, record_async
from .sentences import SentenceBuffer
from .stt import Transcriber
from .tts import Speaker

log = logging.getLogger(__name__)

YES = re.compile(
    r"\b(yes|yeah|yep|sure|go ahead|do it|proceed|confirm|ok|okay|sì|si|certo|procedi|vai|conferma|va bene)\b",
    re.I,
)
GOODBYE = re.compile(
    r"^\W*(goodbye|good night|that'?s all|stop listening|pause|thank you,? (jarvis|aurora)|arrivederci|"
    r"buonanotte|basta così|basta cosi|pausa|smetti di ascoltare|grazie,? (jarvis|aurora))\b",
    re.I,
)


class VoiceLoop:
    def __init__(
        self,
        jarvis: Jarvis,
        *,
        push_to_talk: bool = False,
        follow_up_seconds: float = 6.0,
        conversation: bool | None = None,
    ) -> None:
        self.jarvis = jarvis
        self.settings = jarvis.settings
        self.push_to_talk = push_to_talk
        self.conversation = (
            self.settings.conversation_mode if conversation is None else conversation
        ) and not push_to_talk
        self.follow_up_seconds = follow_up_seconds
        self.speaker = Speaker(self.settings)
        self.transcriber = Transcriber(self.settings)
        self.language = "en" if self.settings.language.startswith("en") else "it"
        self._speech_queue: asyncio.Queue[str | None] = asyncio.Queue()
        self._speaking_task: asyncio.Task[None] | None = None
        jarvis.approver = self.approve
        jarvis.bus.subscribe(self._on_event)

    # ------------------------------------------------------------------ speaking
    async def _speech_worker(self) -> None:
        while True:
            sentence = await self._speech_queue.get()
            if sentence is None:
                break
            await self.jarvis.bus.set_state(State.SPEAKING)
            await self.speaker.speak(sentence, self.language)

    async def say(self, text: str) -> None:
        await self.speaker.speak(text, self.language)

    async def _on_event(self, event: Event) -> None:
        if event.type == "reminder":
            await self.say(self.settings.with_address(event.data["message"]))

    # ------------------------------------------------------------------ approval by voice
    async def approve(self, tool: str, arguments: dict) -> bool:
        detail = arguments.get("command") or arguments.get("name") or ""
        # let the sentence being spoken finish, so the question isn't drowned by the answer
        while self._speaking_task and not self._speaking_task.done() and not self._speech_queue.empty():
            await asyncio.sleep(0.1)
        prompt = (
            f"Mi serve la tua conferma: {tool} {detail}. Procedo?"
            if self.language.startswith("it")
            else self.settings.with_address(
                f"this needs your confirmation: {tool} {detail}. Shall I proceed?"
            )
        )
        await self.say(prompt)
        chime()
        audio = await record_async(max_seconds=5, silence_seconds=0.8, device=self.settings.mic_device)
        text, _ = await self.transcriber.transcribe_async(audio, self.language)
        log.info("approval answer: %r", text)
        return bool(YES.search(text or ""))

    # ------------------------------------------------------------------ one exchange
    async def listen(self, max_seconds: float | None = None, wait_seconds: float = 6.0) -> str:
        await self.jarvis.bus.set_state(State.LISTENING)
        audio = await record_async(
            max_seconds=max_seconds or self.settings.record_max_seconds,
            silence_seconds=self.settings.record_silence_seconds,
            device=self.settings.mic_device,
            wait_seconds=wait_seconds,
        )
        await self.jarvis.bus.set_state(State.TRANSCRIBING)
        text, lang = await self.transcriber.transcribe_async(audio)
        if text:
            self.language = lang
        return text

    async def exchange(self, text: str) -> str:
        buffer = SentenceBuffer()
        self._speaking_task = asyncio.create_task(self._speech_worker())
        final = ""
        try:
            async for event in self.jarvis.brain.ask(text):
                if event["type"] == "text":
                    for sentence in buffer.feed(event["text"]):
                        await self._speech_queue.put(sentence)
                elif event["type"] in ("error", "notice"):
                    await self._speech_queue.put(event["message"])
                elif event["type"] == "final":
                    final = event["text"]
            for sentence in buffer.flush():
                await self._speech_queue.put(sentence)
        finally:
            await self._speech_queue.put(None)
            await self._speaking_task
        return final

    # ------------------------------------------------------------------ main loop
    async def wait_for_trigger(self) -> None:
        if self.push_to_talk:
            await asyncio.to_thread(input, f"[press Enter to talk to {self.settings.name}] ")
            return
        from .wakeword import WakeWordListener

        if not hasattr(self, "_wake"):
            self._wake = WakeWordListener(self.settings)
        await self.jarvis.bus.set_state(State.IDLE)
        await self._wake.wait_async()

    def _bye(self) -> str:
        if self.settings.persona == "study":
            return (
                f"Va bene, mi metto in pausa. Chiamami per nome quando vuoi, {self.settings.address}.".replace(
                    ", .", "."
                )
                if self.language.startswith("it")
                else "All right, I'll pause. Just call my name when you need me."
            )
        return "Buonanotte." if self.language.startswith("it") else "Very good. I'll be here."

    async def _talk(self, text: str, *, conversation: bool) -> None:
        """Keep the exchange going until the user goes quiet (or says goodbye)."""
        while text:
            print(f"You › {text}")
            if GOODBYE.search(text):
                await self.say(self._bye())
                return
            answer = await self.exchange(text)
            print(f"{self.settings.name} › {answer}")
            # conversation mode waits patiently for the next sentence; wake mode gives a short window
            text = await self.listen(
                max_seconds=None if conversation else self.follow_up_seconds,
                wait_seconds=30.0 if conversation else self.follow_up_seconds,
            )
            if conversation and not text:
                text = await self.listen(wait_seconds=60.0)  # still here? keep listening a while longer
        await self.jarvis.bus.set_state(State.IDLE)

    async def run(self) -> None:
        hello = self.jarvis.greeting()
        print(f"{self.settings.name} › {hello}")
        await self.say(hello)
        if self.conversation:
            print('[conversation mode: just talk · say "pausa" / "pause" to stop listening]')
        first = self.conversation
        while True:
            if first:
                first = False
                text = await self.listen(wait_seconds=60.0)
            else:
                try:
                    await self.wait_for_trigger()
                except (KeyboardInterrupt, EOFError):
                    break
                chime()
                text = await self.listen()
            await self._talk(text, conversation=self.conversation)
            await self.jarvis.bus.set_state(State.IDLE)
