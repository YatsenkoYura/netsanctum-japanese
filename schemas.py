from datetime import datetime

from pydantic import BaseModel, Field


class CardView(BaseModel):
    id: str
    front: str
    picture: str
    reading: str
    meaning: str
    topic: str
    speak: str
    typed: bool
    new: bool
    # Missed often: the page says so, to slow down on it.
    hard: bool = False
    # A sentence from the lessons: (text, reading) pieces, the reading empty where none is needed.
    example: list[tuple[str, str]] = []
    example_ru: str = ""


class NextCard(BaseModel):
    due: int
    new: int
    card: CardView | None
    # Shown when no new cards come although the deck has some left.
    held_back: bool = False


class CardAnswer(BaseModel):
    """``typed`` for a written answer, ``known`` for a self-judged one, neither for a first showing."""

    card_id: str = Field(max_length=64)
    typed: str | None = Field(default=None, max_length=200)
    known: bool | None = None
    # On a first showing: the learner knows the word already.
    already_known: bool = False
    # The browser's calendar day, for the series of days studied.
    day: str | None = Field(default=None, max_length=10)


class CardResult(BaseModel):
    # A wrong typed answer is not recorded yet: the learner may still count it as a typo.
    correct: bool | None
    recorded: bool = True
    reading: str
    speak: str
    due_at: datetime | None
    example: list[tuple[str, str]] = []
    example_ru: str = ""


class ExerciseAnswer(BaseModel):
    index: int = Field(ge=0)
    answer: str = Field(max_length=300)
    day: str | None = Field(default=None, max_length=10)


class Verdict(BaseModel):
    correct: bool
    expected: str
