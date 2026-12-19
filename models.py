from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class JapaneseLessonProgress(Base):
    """A finished lesson. The material itself lives in ``content/``, not here."""

    __tablename__ = "japanese_lesson_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "lesson_id", name="uq_japanese_lesson_progress_user_lesson"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    lesson_id: Mapped[str] = mapped_column(String(64), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class JapaneseCard(Base):
    """One card the owner has started; unstarted cards have no row."""

    __tablename__ = "japanese_card"
    __table_args__ = (UniqueConstraint("user_id", "card_id", name="uq_japanese_card_user_card"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    card_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stage: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lapses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class JapaneseExerciseResult(Base):
    """The last answer to one exercise of a lesson, so that a lesson can be left and resumed."""

    __tablename__ = "japanese_exercise_result"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "lesson_id", "exercise_key", name="uq_japanese_exercise_result_user_task"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    lesson_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # From the exercise's content, not its place: exercises are added and moved between lessons.
    exercise_key: Mapped[str] = mapped_column(String(32), nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answer: Mapped[str] = mapped_column(String(300), nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class JapaneseStudyDay(Base):
    """A day the owner studied, by the owner's own calendar: the series of days is counted from it."""

    __tablename__ = "japanese_study_day"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_japanese_study_day_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # YYYY-MM-DD as the browser saw it, so that midnight is the owner's.
    day: Mapped[str] = mapped_column(String(10), nullable=False)
