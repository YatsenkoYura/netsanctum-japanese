from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.japanese import srs
from app.modules.japanese.decks import OPT_IN, Card, Deck, Word
from app.modules.japanese.models import (
    JapaneseCard,
    JapaneseExerciseResult,
    JapaneseLessonProgress,
    JapaneseStudyDay,
)

# The daily allowance of new cards is counted over the last day, whatever the time zone.
NEW_WINDOW = timedelta(hours=20)
# With this many reviews waiting, new cards slow down, and then stop: a backlog must not snowball.
SLOW_DOWN = 50
STOP_NEW = 100


def new_allowance(daily_new: int, backlog: int) -> int:
    if backlog >= STOP_NEW:
        return 0
    return daily_new // 2 if backlog >= SLOW_DOWN else daily_new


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
    deck: Deck, started: dict[str, JapaneseCard], now: datetime, backlog: int | None = None
) -> tuple[list[Card], list[Card], list[Card]]:
    """Cards due now, new ones still allowed today, and ones that may be asked early.

    ``backlog`` is the number of reviews waiting, by default this deck's own.
    """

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
    allowed = new_allowance(deck.daily_new, len(due) if backlog is None else backlog)
    return due, fresh[: max(allowed - introduced, 0)], early


def today_queue(
    decks: list[Deck], started: dict[str, JapaneseCard], now: datetime
) -> tuple[list[Card], list[Card], list[Card]]:
    """One sitting over several decks: every review first, oldest first, then the new cards."""
    reviews = [deck_queue(deck, started, now)[0] for deck in decks]
    backlog = sum(map(len, reviews))
    due, fresh, early = [], [], []
    for deck in decks:
        deck_due, deck_fresh, deck_early = deck_queue(deck, started, now, backlog)
        due += deck_due
        if deck.id not in OPT_IN or any(card.id in started for card in deck.cards):
            fresh += deck_fresh
        early += deck_early

    def by_due(card: Card) -> datetime:
        return _aware(started[card.id].due_at)

    return sorted(due, key=by_due), fresh, sorted(early, key=by_due)


async def answer_card(
    db: AsyncSession,
    user_id: int,
    card_id: str,
    known: bool | None,
    now: datetime,
    already_known: bool = False,
) -> datetime:
    """Record one answer; ``None`` means the card was only shown for the first time.

    ``already_known`` on a first showing skips the learning steps.
    """
    row = await db.scalar(
        select(JapaneseCard).where(JapaneseCard.user_id == user_id, JapaneseCard.card_id == card_id)
    )
    if row is None:
        stage = srs.KNOWN if already_known else 0
        due_at = now + (srs.INTERVALS[stage] if already_known else srs.RETRY)
        row = JapaneseCard(
            user_id=user_id, card_id=card_id, stage=stage, lapses=0, due_at=due_at, created_at=now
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


# A word missed this often is shown as hard.
HARD = 3
# A word missed in a lesson exercise is asked again this soon.
PULL = timedelta(hours=1)


def word_status(word: Word, started: dict[str, JapaneseCard]) -> str:
    """new, learning, known or hard, from the word's two cards."""
    read, write = started.get(f"read:{word.key}"), started.get(f"write:{word.key}")
    if not read:
        return "new"
    if read.lapses + (write.lapses if write else 0) >= HARD:
        return "hard"
    return "known" if read.stage >= srs.KNOWN else "learning"


async def record_day(db: AsyncSession, user_id: int, day: str | None, now: datetime) -> None:
    """Note that the owner studied on their own calendar day; a day far from now is ignored."""
    if not day:
        return
    try:
        seen = date.fromisoformat(day)
    except ValueError:
        return
    if abs((seen - now.date()).days) > 1:
        return
    exists = await db.scalar(
        select(JapaneseStudyDay.id).where(JapaneseStudyDay.user_id == user_id, JapaneseStudyDay.day == day)
    )
    if exists is None:
        db.add(JapaneseStudyDay(user_id=user_id, day=day))
        try:
            await db.commit()
        except IntegrityError:
            # Another answer of the same moment wrote the day first.
            await db.rollback()


async def study_days(db: AsyncSession, user_id: int) -> list[str]:
    rows = await db.scalars(select(JapaneseStudyDay.day).where(JapaneseStudyDay.user_id == user_id))
    return sorted(rows)


async def pull_forward(db: AsyncSession, user_id: int, card_ids: set[str], now: datetime) -> None:
    """Bring the cards of words missed in a lesson back soon, a step lower: the miss is a hint."""
    if not card_ids:
        return
    rows = await db.scalars(
        select(JapaneseCard).where(JapaneseCard.user_id == user_id, JapaneseCard.card_id.in_(card_ids))
    )
    for row in rows:
        if _aware(row.due_at) > now + timedelta(days=1):
            row.stage, row.due_at = max(row.stage - 1, 0), now + PULL
    await db.commit()


def coming(decks: list[Deck], started: dict[str, JapaneseCard], now: datetime, until: datetime) -> int:
    """Reviews that fall due before ``until``: what the next sitting holds if nothing new is begun."""
    return sum(
        1
        for deck in decks
        for card in deck.cards
        if card.id in started and now < _aware(started[card.id].due_at) <= until
    )
