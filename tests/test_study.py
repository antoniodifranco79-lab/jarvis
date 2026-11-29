"""Aurora, the study companion: persona, voice, flashcards, study sessions and the voice-first HUD protocol."""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timedelta
from types import SimpleNamespace

from conftest import FakeClient, text_message
from starlette.testclient import TestClient

from jarvis.app import Jarvis
from jarvis.config import Settings
from jarvis.events import EventBus
from jarvis.memory import Flashcard, Memory, schedule_review
from jarvis.persona import build_system_prompt, greeting
from jarvis.server.app import create_app
from jarvis.tools import ToolContext, build_registry
from jarvis.tools.files import extract_text
from jarvis.voice.loop import GOODBYE
from jarvis.voice.tts import pick_offline_voice
from jarvis.voice.wakeword import wake_names


def test_study_persona_is_the_default_with_a_female_voice(tmp_path):
    s = Settings(data_dir=tmp_path, workspace=tmp_path / "ws")
    assert s.persona == "study" and s.name == "Aurora" and s.address == ""
    assert s.voice_it == "it-IT-IsabellaNeural" and s.voice_en == "en-US-AvaNeural"
    assert s.speech_rate.startswith("-") and s.speech_pitch.startswith("-")
    assert s.conversation_mode
    assert s.with_address("tempo scaduto") == "Tempo scaduto"
    jarvis = Settings(persona="jarvis")
    assert jarvis.name == "J.A.R.V.I.S." and jarvis.address == "Sir" and jarvis.voice_en == "en-GB-RyanNeural"
    assert jarvis.with_address("time's up") == "Sir, time's up"
    custom = Settings(tts_voice_it="it-IT-ElsaNeural", assistant_name="Musa", user_name="Antonio")
    assert custom.voice_it == "it-IT-ElsaNeural" and custom.name == "Musa"
    assert custom.with_address("pausa finita") == "Antonio, pausa finita"


def test_study_prompt_and_greeting():
    s = Settings(user_name="Antonio", language="it")
    prompt = build_system_prompt(s, "voice")
    assert "Aurora" in prompt and "study companion" in prompt and "Antonio" in prompt
    assert "add_flashcard" in prompt and "ONE" in prompt and "no markdown" in prompt
    assert build_system_prompt(s, "voice") == prompt  # frozen: cache-friendly
    anonymous = build_system_prompt(Settings(), "voice")
    assert "ask for it early" in anonymous
    hello = greeting(s, now=datetime(2026, 3, 2, 9, 0))
    assert "Antonio" in hello and hello.startswith(("Buongiorno", "Ciao"))
    assert greeting(Settings(), now=datetime(2026, 3, 2, 9, 0), language="en").startswith(
        ("Good morning.", "Morning.")
    )


def test_offline_voice_prefers_an_italian_female_voice():
    voices = [
        SimpleNamespace(name="Microsoft David", id="david", gender="male", languages=["en_US"]),
        SimpleNamespace(name="Microsoft Zira", id="zira", gender="female", languages=["en_US"]),
        SimpleNamespace(name="Microsoft Elsa - Italian (Italy)", id="elsa", gender=None, languages=[]),
    ]
    assert pick_offline_voice(voices, "study") == "elsa"
    assert pick_offline_voice(voices[:2], "study") == "zira"
    assert pick_offline_voice(voices[:1], "study") is None  # never a male voice for Aurora


def test_wake_names_and_goodbyes():
    assert wake_names(Settings()) == ("aurora",)
    assert "jarvis" in wake_names(Settings(persona="jarvis"))
    for phrase in ("Basta così, grazie", "pausa", "Grazie Aurora", "that's all"):
        assert GOODBYE.search(phrase), phrase
    assert not GOODBYE.search("facciamo una pausa tra dieci minuti?")  # only at the start of a sentence
    assert not GOODBYE.search("spiegami la fotosintesi")


def test_sm2_schedule():
    now = datetime(2026, 1, 1, 12, 0)
    card = Flashcard(1, "storia", "Q", "A", 2.5, 0, 0, 0, now)
    first = schedule_review(card, 4, now)
    assert first.reps == 1 and first.interval_days == 1 and first.due_at == now + timedelta(days=1)
    second = schedule_review(first, 5, now)
    assert second.interval_days == 6 and second.ease > first.ease
    third = schedule_review(second, 4, now)
    assert third.interval_days > 6
    lapse = schedule_review(third, 1, now)
    assert lapse.reps == 0 and lapse.lapses == 1 and lapse.due_at == now + timedelta(minutes=10)
    assert lapse.ease >= 1.3


def test_flashcards_and_stats_in_memory():
    m = Memory(":memory:")
    a = m.add_flashcard("Capitale d'Australia?", "Canberra", "Geografia")
    m.add_flashcard("2+2", "4", "matematica")
    assert a.deck == "geografia"
    assert {c.id for c in m.due_flashcards()} == {a.id, a.id + 1}
    assert [c.id for c in m.due_flashcards("geografia")] == [a.id]
    m.review_flashcard(a.id, 5)
    assert [c.deck for c in m.due_flashcards()] == ["matematica"]
    assert {d["deck"]: d["due"] for d in m.decks()} == {"geografia": 0, "matematica": 1}
    now = datetime.now()
    m.log_study("focus", "Storia", 25, at=now - timedelta(days=1))
    m.log_study("focus", "storia", 30, at=now - timedelta(days=2))
    m.log_study("quiz", "storia", 5, correct=4, total=5, at=now - timedelta(days=1))
    stats = m.study_stats(7, now)
    assert stats["streak_days"] == 2 and stats["total_minutes"] == 60
    assert stats["subjects"][0] == {"subject": "storia", "minutes": 60, "quiz_accuracy": "80%"}
    assert stats["flashcards"] == 2 and stats["flashcards_due"] == 1


async def test_study_tools(tmp_path):
    settings = Settings(data_dir=tmp_path, workspace=tmp_path / "ws")
    memory = Memory(":memory:")
    reg = build_registry(ToolContext(settings, memory, EventBus()))
    for name in ("add_flashcard", "due_flashcards", "grade_flashcard", "start_study_session", "study_stats"):
        assert name in reg
    r = await reg.execute("add_flashcard", {"front": "H2O?", "back": "Acqua", "deck": "chimica"})
    assert not r.is_error and "#1" in r.content
    due = json.loads((await reg.execute("due_flashcards", {})).content)
    assert due["due"][0]["front"] == "H2O?"
    assert not (await reg.execute("grade_flashcard", {"card_id": 1, "grade": 4})).is_error
    assert (await reg.execute("grade_flashcard", {"card_id": 99, "grade": 4})).is_error
    assert (await reg.execute("grade_flashcard", {"card_id": 1, "grade": 9})).is_error
    started = await reg.execute(
        "start_study_session", {"subject": "chimica", "minutes": 25, "break_minutes": 5}
    )
    assert not started.is_error
    pending = memory.pending_reminders()
    assert len(pending) == 2 and "25 minuti" in pending[0].message
    assert (pending[1].due_at - pending[0].due_at) == timedelta(minutes=5)
    assert (await reg.execute("start_study_session", {"subject": "x", "minutes": 1})).is_error
    assert not (await reg.execute("record_quiz", {"subject": "chimica", "correct": 3, "total": 4})).is_error
    assert (await reg.execute("record_quiz", {"subject": "chimica", "correct": 5, "total": 4})).is_error
    stats = json.loads((await reg.execute("study_stats", {})).content)
    assert stats["subjects"][0]["subject"] == "chimica" and stats["streak_days"] == 1


def test_read_docx_without_dependencies(tmp_path):
    path = tmp_path / "appunti.docx"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(
            "word/document.xml",
            "<w:document><w:body><w:p><w:r><w:t>Il ciclo di Krebs</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>produce ATP &amp; NADH</w:t></w:r></w:p></w:body></w:document>",
        )
    text = extract_text(path)
    assert "Il ciclo di Krebs" in text and "ATP & NADH" in text and "\n" in text


def _app(settings):
    settings.tts_engine = "none"
    jarvis = Jarvis(
        settings, client=FakeClient([text_message("Ciao! Cosa studiamo?")]), memory=Memory(":memory:")
    )
    return create_app(settings, jarvis=jarvis), jarvis


def test_hud_hello_and_turn_protocol(tmp_path):
    settings = Settings(data_dir=tmp_path, workspace=tmp_path / "ws", provider="anthropic", language="it")
    app, _ = _app(settings)
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert (
            hello["assistant"] == "Aurora" and hello["persona"] == "study" and hello["conversation"] is True
        )
        assert hello["server_voice"] is False
        ws.send_json({"type": "greet"})
        kinds = []
        while "turn_done" not in kinds:
            kinds.append(ws.receive_json()["type"])
        assert kinds == ["speak", "turn_done"]
        ws.send_json({"type": "played"})
        ws.send_json({"type": "ask", "text": "ciao"})
        seen = []
        while not seen or seen[-1]["type"] != "turn_done":
            seen.append(ws.receive_json())
        types = [m["type"] for m in seen]
        assert types.index("final") < types.index("turn_done")
        assert any(m["type"] == "speak" and "studiamo" in m["text"] for m in seen)
        ws.send_json({"type": "voice", "listening": False})
        while (msg := ws.receive_json())["type"] != "voice":
            pass
        assert msg["listening"] is False
