"""Study tools: flashcards with spaced repetition, focus sessions (Pomodoro), quiz scores and progress stats."""

from __future__ import annotations

from datetime import datetime, timedelta

from . import ToolContext
from .base import ToolRegistry, ToolResult


def register(registry: ToolRegistry, ctx: ToolContext) -> None:
    memory = ctx.memory
    english = ctx.settings.language.lower().startswith("en")

    @registry.tool()
    def add_flashcard(front: str, back: str, deck: str = "generale") -> ToolResult:
        """Save a flashcard for spaced-repetition review. Call it, even unprompted, whenever a definition,
        date, formula, term or key idea is worth memorising, and when the user asks to "make a flashcard".
        Keep the front a short question and the back a short, exact answer.

        Args:
            front: The question side, e.g. "In che anno è caduto l'Impero romano d'Occidente?".
            back: The answer side, e.g. "476 d.C., con la deposizione di Romolo Augustolo.".
            deck: The subject or exam it belongs to, e.g. "storia", "anatomia", "diritto privato".
        """
        if not front.strip() or not back.strip():
            return ToolResult.error("Both front and back are required.")
        card = memory.add_flashcard(front, back, deck)
        return ToolResult(f"Flashcard #{card.id} saved in deck '{card.deck}'.")

    @registry.tool()
    def due_flashcards(deck: str = "", limit: int = 10) -> dict:
        """Get the flashcards that are due for review now. Call it when the user wants to review, repeat,
        "ripassare" or "fare le flashcard". Then ask each card's front aloud, one at a time, wait for the
        answer, judge it and call grade_flashcard. Never read the back before the user has answered.

        Args:
            deck: Only this deck (subject); empty for every deck.
            limit: How many cards to fetch (1-50).
        """
        limit = max(1, min(50, limit))
        cards = memory.due_flashcards(deck, limit)
        return {
            "due": [c.to_dict() for c in cards],
            "decks": memory.decks(),
            "note": "Ask the fronts one at a time; keep the backs to yourself until the user answers.",
        }

    @registry.tool()
    def grade_flashcard(card_id: int, grade: int) -> ToolResult:
        """Record how well the user remembered a flashcard; it schedules the next review (SM-2).

        Args:
            card_id: The card's numeric id.
            grade: 0-2 = forgot or wrong, 3 = right but with effort, 4 = right, 5 = instant and perfect.
        """
        if not 0 <= grade <= 5:
            return ToolResult.error("grade must be between 0 and 5.")
        card = memory.review_flashcard(card_id, grade)
        if card is None:
            return ToolResult.error(f"No flashcard with id {card_id}.")
        memory.log_study("review", card.deck, minutes=0.5, correct=int(grade >= 3), total=1)
        when = (
            "in 10 minutes"
            if grade < 3
            else f"in {card.interval_days:.0f} day(s), on {card.due_at.strftime('%A %d %B')}"
        )
        return ToolResult(f"Card #{card_id} graded {grade}; next review {when}.")

    @registry.tool()
    def list_decks() -> dict:
        """List flashcard decks with how many cards each has and how many are due now."""
        return {"decks": memory.decks()}

    @registry.tool()
    def delete_flashcard(card_id: int) -> ToolResult:
        """Delete a flashcard (when it is wrong, duplicated, or the user asks).

        Args:
            card_id: The card's numeric id.
        """
        if memory.delete_flashcard(card_id):
            return ToolResult(f"Flashcard #{card_id} deleted.")
        return ToolResult.error(f"No flashcard with id {card_id}.")

    @registry.tool()
    def start_study_session(subject: str, minutes: int = 25, break_minutes: int = 5) -> ToolResult:
        """Start a timed focus session (Pomodoro): the assistant will announce aloud when the focus time is
        over and again when the break ends. Call it for "let's study for half an hour", "facciamo un pomodoro",
        "concentriamoci su chimica".

        Args:
            subject: What is being studied, e.g. "analisi 1", "inglese", "storia contemporanea".
            minutes: Length of the focus block in minutes (5-120).
            break_minutes: Length of the break afterwards in minutes (0 for no break reminder).
        """
        if not 5 <= minutes <= 120:
            return ToolResult.error("minutes must be between 5 and 120.")
        break_minutes = max(0, min(60, break_minutes))
        now = datetime.now()
        end = now + timedelta(minutes=minutes)
        subject = subject.strip() or "studio"
        if english:
            focus_msg = f"time's up! {minutes} minutes of {subject} done. " + (
                f"Take a {break_minutes}-minute break." if break_minutes else "Well done."
            )
            break_msg = f"break's over. Shall we get back to {subject}?"
        else:
            focus_msg = f"tempo! {minutes} minuti di {subject} fatti. " + (
                f"Ora {break_minutes} minuti di pausa." if break_minutes else "Ottimo lavoro."
            )
            break_msg = f"la pausa è finita. Riprendiamo con {subject}?"
        first = memory.add_reminder(focus_msg, end)
        ids = [first.id]
        if break_minutes:
            ids.append(memory.add_reminder(break_msg, end + timedelta(minutes=break_minutes)).id)
        memory.log_study("focus", subject, minutes=minutes, notes="session started")
        return ToolResult(
            f"Focus session on '{subject}' started: {minutes} min until {end.strftime('%H:%M')}"
            + (f", then a {break_minutes}-min break" if break_minutes else "")
            + f". Reminder ids: {ids} (cancel_reminder stops them)."
        )

    @registry.tool()
    def log_study(subject: str, minutes: int, notes: str = "") -> ToolResult:
        """Record study time done without a timed session ("I studied two hours of physics this morning").

        Args:
            subject: The subject.
            minutes: Minutes studied.
            notes: Optional: what was covered.
        """
        if minutes <= 0:
            return ToolResult.error("minutes must be positive.")
        memory.log_study("focus", subject, minutes=minutes, notes=notes)
        return ToolResult(f"Logged {minutes} minutes of {subject}.")

    @registry.tool()
    def record_quiz(subject: str, correct: int, total: int) -> ToolResult:
        """Save the result of a quiz you just ran with the user, so progress can be tracked over time.

        Args:
            subject: The quiz topic.
            correct: How many answers were right.
            total: How many questions were asked.
        """
        if total <= 0 or not 0 <= correct <= total:
            return ToolResult.error("Need 0 <= correct <= total and total > 0.")
        memory.log_study("quiz", subject, minutes=total * 1.0, correct=correct, total=total)
        return ToolResult(f"Quiz on {subject}: {correct}/{total} ({round(100 * correct / total)}%) saved.")

    @registry.tool()
    def study_stats(days: int = 7) -> dict:
        """How the user's studying is going: minutes per subject, quiz accuracy, streak of consecutive study
        days, flashcards total and due. Call it for "how am I doing?", "quanto ho studiato questa settimana?".

        Args:
            days: Period to look back over, in days.
        """
        return memory.study_stats(max(1, min(365, days)))
