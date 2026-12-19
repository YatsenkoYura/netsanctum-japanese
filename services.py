from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.japanese import srs
from app.modules.japanese.decks import Card, Deck
from app.modules.japanese.models import JapaneseCard, JapaneseExerciseResult, JapaneseLessonProgress

# The daily allowance of new cards is counted over the last day, whatever the time zone.
NEW_WINDOW = timedelta(hours=20)


async def completed_lesson_ids(db: AsyncSession, user_id: int) -> set[str]:
    result = await db.execute(
        select(JapaneseLessonProgress.lesson_id).where(JapaneseLessonProgress.user_id == user_id)
    )
    return set(result.scalars())


async def set_lesson_completed(db: AsyncSession, user_id: int, lesson_id: str, done: bool) -> None:
    """Mark or unmark a lesson; repeating either changes nothing."""
    if not done:
        await db.execute(
            delete(JapaneseLessonProgress).where(
                JapaneseLessonProgress.user_id == user_id,
                JapaneseLessonProgress.lesson_id == lesson_id,
            )
        )
    elif lesson_id not in await completed_lesson_ids(db, user_id):
        db.add(JapaneseLessonProgress(user_id=user_id, lesson_id=lesson_id))
    await db.commit()


def _aware(moment: datetime) -> datetime:
    # SQLite gives the stored UTC time back without its zone.
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


async def started_cards(db: AsyncSession, user_id: int) -> dict[str, JapaneseCard]:
    result = await db.execute(select(JapaneseCard).where(JapaneseCard.user_id == user_id))
    return {row.card_id: row for row in result.scalars()}


def _answerable(row: JapaneseCard, now: datetime) -> bool:
    return _aware(row.due_at) <= (now + srs.AHEAD if row.stage == 0 else now)


def deck_queue(
    deck: Deck, started: dict[str, JapaneseCard], now: datetime
) -> tuple[list[Card], list[Card], list[Card]]:
    """Cards due now, new ones still allowed today, and ones that may be asked early."""

    def by_due(card: Card) -> datetime:
        return _aware(started[card.id].due_at)

    open_cards = sorted(
        (card for card in deck.cards if card.id in started and _answerable(started[card.id], now)), key=by_due
    )
    due = [card for card in open_cards if by_due(card) <= now]
    early = [card for card in open_cards if by_due(card) > now]
    introduced = sum(
        1
        for card in deck.cards
        if card.id in started and now - _aware(started[card.id].created_at) < NEW_WINDOW
    )
    fresh = [
        card
        for card in deck.cards
        if card.id not in started
        and (card.after is None or (card.after in started and started[card.after].stage >= srs.LEARNED))
    ]
    return due, fresh[: max(deck.daily_new - introduced, 0)], early


async def answer_card(
    db: AsyncSession, user_id: int, card_id: str, known: bool | None, now: datetime
) -> datetime:
    """Record one answer; ``None`` means the card was only shown for the first time."""
    row = await db.scalar(
        select(JapaneseCard).where(JapaneseCard.user_id == user_id, JapaneseCard.card_id == card_id)
    )
    if row is None:
        row = JapaneseCard(
            user_id=user_id, card_id=card_id, stage=0, lapses=0, due_at=now + srs.RETRY, created_at=now
        )
        db.add(row)
    elif known is not None and _answerable(row, now):
        row.stage, row.due_at = srs.schedule(row.stage, known, now)
        row.lapses += 0 if known else 1
    # An answer for a card that is not due is a repeated request: nothing moves.
    due_at = _aware(row.due_at)
    await db.commit()
    return due_at


async def exercise_results(
    db: AsyncSession, user_id: int, lesson_id: str
) -> dict[str, JapaneseExerciseResult]:
    rows = await db.scalars(
        select(JapaneseExerciseResult).where(
            JapaneseExerciseResult.user_id == user_id, JapaneseExerciseResult.lesson_id == lesson_id
        )
    )
    return {row.exercise_key: row for row in rows}


async def save_exercise_result(
    db: AsyncSession, user_id: int, lesson_id: str, key: str, correct: bool, answer: str, now: datetime
) -> None:
    """Keep the last answer: a second try replaces the first."""
    row = await db.scalar(
        select(JapaneseExerciseResult).where(
            JapaneseExerciseResult.user_id == user_id,
            JapaneseExerciseResult.lesson_id == lesson_id,
            JapaneseExerciseResult.exercise_key == key,
        )
    )
    if row is None:
        db.add(
            JapaneseExerciseResult(
                user_id=user_id,
                lesson_id=lesson_id,
                exercise_key=key,
                correct=correct,
                answer=answer,
                answered_at=now,
            )
        )
    else:
        row.correct, row.answer, row.answered_at = correct, answer, now
    await db.commit()
