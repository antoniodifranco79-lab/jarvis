"""Text-to-speech. Default engine: Microsoft Edge neural voices (free, no key). The study persona speaks
with ``it-IT-IsabellaNeural`` / ``en-US-AvaNeural``, slightly slower and lower for a warm, velvety tone;
the Jarvis persona keeps ``en-GB-RyanNeural``. ElevenLabs and the offline pyttsx3 engine are alternatives."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..config import Settings
from .sentences import guess_language

log = logging.getLogger(__name__)

_MARKDOWN = re.compile(r"[*_`#>]+|\[([^\]]+)\]\([^)]+\)")


def clean_for_speech(text: str) -> str:
    text = _MARKDOWN.sub(lambda m: m.group(1) or "", text)
    text = re.sub(r"https?://\S+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def find_player() -> list[str] | None:
    for name, args in (
        ("afplay", []),
        ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
        ("mpv", ["--no-video", "--really-quiet"]),
        ("mpg123", ["-q"]),
        ("cvlc", ["--play-and-exit", "--quiet"]),
    ):
        path = shutil.which(name)
        if path:
            return [path, *args]
    return None


async def play_file(path: Path) -> None:
    player = find_player()
    if player is None:
        try:  # pure-python fallback: sounddevice + soundfile (needs libsndfile with mp3 support)
            import sounddevice as sd
            import soundfile as sf

            data, rate = await asyncio.to_thread(sf.read, str(path), dtype="float32")
            await asyncio.to_thread(sd.play, data, rate)
            await asyncio.to_thread(sd.wait)
            return
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("no audio player found: install ffmpeg (ffplay) or mpv") from exc
    proc = await asyncio.create_subprocess_exec(
        *player, str(path), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    await proc.wait()


FEMALE_HINTS = re.compile(
    r"\b(female|woman|elsa|isabella|alice|federica|paola|zira|hazel|susan|samantha|victoria|karen|"
    r"serena|sonia|ava|aria|jenny)\b"
)


def pick_offline_voice(voices, persona: str) -> str | None:
    """Choose a system voice id for pyttsx3: a female voice (Italian first) for the study persona,
    a British male voice for Jarvis."""

    def describe(v) -> str:
        gender = str(getattr(v, "gender", "") or "")
        langs = " ".join(str(x) for x in (getattr(v, "languages", None) or []))
        return f"{v.name} {v.id} {gender} {langs}".lower()

    voices = list(voices or [])
    if persona == "study":
        female = [v for v in voices if FEMALE_HINTS.search(describe(v))]
        female.sort(key=lambda v: 0 if re.search(r"ital|\bit[-_]", describe(v)) else 1)
        return female[0].id if female else None
    for v in voices:
        d = describe(v)
        if "english" in d and ("gb" in d or "british" in d):
            return v.id
    return None


FISH_TTS_URL = "https://api.fish.audio/v1/tts"


async def fish_tts(settings: Settings, text: str) -> bytes:
    """Fish Audio text-to-speech: MP3 bytes in the configured voice (``JARVIS_FISH_VOICE_ID``)."""
    import httpx

    key = settings.fish_api_key or os.environ.get("FISH_API_KEY", "")
    if not key:
        raise RuntimeError("Fish Audio needs JARVIS_FISH_API_KEY (create one at fish.audio, API keys)")
    body = {
        "text": text,
        "reference_id": settings.fish_voice_id,
        "format": "mp3",
        "mp3_bitrate": 128,
        "latency": "balanced",
        "normalize": True,
        "prosody": {"speed": settings.fish_speed, "volume": 0},
    }
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            FISH_TTS_URL,
            headers={"Authorization": f"Bearer {key}", "model": settings.fish_model},
            json=body,
        )
    if r.status_code != 200:
        try:
            detail = r.json().get("message", "")
        except ValueError:
            detail = r.text[:200]
        raise RuntimeError(f"Fish Audio error {r.status_code}: {detail}")
    return r.content


class Speaker:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine = settings.tts_engine
        self._pyttsx = None

    def voice_for(self, text: str, language: str | None = None) -> str:
        lang = language or guess_language(text)
        return self.settings.voice_it if lang.startswith("it") else self.settings.voice_en

    async def synthesize(self, text: str, language: str | None = None) -> bytes | None:
        """Return MP3 bytes (or None when the engine speaks directly / is disabled)."""
        text = clean_for_speech(text)
        if not text or self.engine == "none":
            return None
        if self.engine == "edge":
            import edge_tts

            communicate = edge_tts.Communicate(
                text,
                self.voice_for(text, language),
                rate=self.settings.speech_rate,
                pitch=self.settings.speech_pitch,
            )
            chunks = bytearray()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    chunks.extend(chunk["data"])
            return bytes(chunks)
        if self.engine == "fish":
            return await fish_tts(self.settings, text)
        if self.engine == "elevenlabs":
            import httpx

            if not (self.settings.elevenlabs_api_key and self.settings.elevenlabs_voice_id):
                raise RuntimeError(
                    "ElevenLabs needs JARVIS_ELEVENLABS_API_KEY and JARVIS_ELEVENLABS_VOICE_ID"
                )
            async with httpx.AsyncClient(timeout=60) as client:
                r = await client.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{self.settings.elevenlabs_voice_id}",
                    headers={"xi-api-key": self.settings.elevenlabs_api_key, "accept": "audio/mpeg"},
                    json={
                        "text": text,
                        "model_id": "eleven_multilingual_v2",
                        "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.35},
                    },
                )
                r.raise_for_status()
                return r.content
        return None  # pyttsx3 speaks directly, no bytes

    async def speak(self, text: str, language: str | None = None) -> None:
        text = clean_for_speech(text)
        if not text or self.engine == "none":
            return
        try:
            if self.engine == "pyttsx3":
                await asyncio.to_thread(self._speak_pyttsx3, text)
                return
            audio = await self.synthesize(text, language)
            if not audio:
                return
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp.write(audio)
                path = Path(tmp.name)
            try:
                await play_file(path)
            finally:
                path.unlink(missing_ok=True)
        except Exception as exc:  # noqa: BLE001 - speech must never crash the assistant
            log.warning("speech failed: %s", exc)

    def _speak_pyttsx3(self, text: str) -> None:
        import pyttsx3

        if self._pyttsx is None:
            self._pyttsx = pyttsx3.init()
            voice_id = pick_offline_voice(self._pyttsx.getProperty("voices"), self.settings.persona)
            if voice_id:
                self._pyttsx.setProperty("voice", voice_id)
            if self.settings.persona == "study":
                self._pyttsx.setProperty("rate", 165)
        self._pyttsx.say(text)
        self._pyttsx.runAndWait()
