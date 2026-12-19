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


class NextCard(BaseModel):
    due: int
    new: int
    card: CardView | None


class CardAnswer(BaseModel):
    """``typed`` for a written answer, ``known`` for a self-judged one, neither for a first showing."""

    card_id: str = Field(max_length=64)
    typed: str | None = Field(default=None, max_length=200)
    known: bool | None = None


class CardResult(BaseModel):
    correct: bool | None
    reading: str
    speak: str
    due_at: datetime


class ExerciseAnswer(BaseModel):
    index: int = Field(ge=0)
    answer: str = Field(max_length=300)


class Verdict(BaseModel):
    correct: bool
    expected: str
