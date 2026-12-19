"""Course material: JSON files under ``content/<level>/``, validated on load.

``course.json`` describes the level; every file in ``lessons/`` is one lesson,
ordered by file name. Japanese text is written in kana with spaces between words
and particles.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.japanese.kana import to_hiragana

CONTENT_DIR = Path(__file__).resolve().parent / "content"


class _Strict(BaseModel):
    # A misspelled key would otherwise drop a section without a word.
    model_config = ConfigDict(extra="forbid", frozen=True)


class Phrase(_Strict):
    ja: str
    ru: str

    @property
    def hiragana(self) -> str:
        """The line in hiragana only, or nothing when it is written so already."""
        converted = to_hiragana(self.ja)
        return "" if converted == self.ja else converted


class Theory(_Strict):
    heading: str
    paragraphs: tuple[str, ...]


class Grammar(_Strict):
    pattern: str
    explanation: str
    examples: tuple[Phrase, ...] = Field(min_length=1)


class Passage(_Strict):
    # A text to read, or one that is only heard until the learner opens it.
    kind: Literal["reading", "listening"]
    title: str
    lines: tuple[Phrase, ...] = Field(min_length=1)


class Exercise(_Strict):
    # choice: pick an option; order: assemble the tiles; input: type it; listen: type what is heard.
    type: Literal["choice", "order", "input", "listen"]
    question: str
    # A Japanese prompt shown under the question, so that the task itself is in Japanese.
    ja: str = ""
    # The textbook an adapted task comes from; its licence asks for the credit to be shown.
    source: str = ""
    # The worked example of a drill; tasks of one source share it.
    model: str = ""
    options: tuple[str, ...] = ()
    # Set on the generated exercises that test the kanji of the lesson's words.
    kanji: Literal["", "reading", "writing"] = ""
    # Shown with the verdict: the meaning of a word whose kanji were to be read.
    note: str = ""
    answers: tuple[str, ...] = Field(min_length=1)
    # Asks about a listening passage, so it needs the voice as well.
    audio: bool = False

    @model_validator(mode="after")
    def _options_fit_the_type(self):
        if self.type == "choice" and self.answers[0] not in self.options:
            raise ValueError(f"The answer is not among the options: {self.question}")
        if self.type == "order":
            assembled = sorted("".join(self.options))
            if any(assembled != sorted(answer.replace(" ", "")) for answer in self.answers):
                raise ValueError(f"The tiles do not build the answer: {self.question}")
        if self.type in ("input", "listen") and self.options:
            raise ValueError(f"A typed exercise has no options: {self.question}")
        return self


class Lesson(_Strict):
    # Stored with the owner's progress: never change the id of a published lesson.
    id: str = Field(pattern=r"^[a-z0-9-]+$", max_length=64)
    title: str
    # One emoji for the course map.
    icon: str = ""
    summary: str
    theory: tuple[Theory, ...] = ()
    grammar: tuple[Grammar, ...] = ()
    dialogue: tuple[Phrase, ...] = ()
    vocabulary: tuple[Phrase, ...] = ()
    passages: tuple[Passage, ...] = ()
    exercises: tuple[Exercise, ...] = ()


class Course(_Strict):
    level: str
    title: str
    description: str
    lessons: tuple[Lesson, ...] = ()


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_courses() -> tuple[Course, ...]:
    courses = tuple(
        Course(
            **_read(folder / "course.json"),
            level=folder.name,
            lessons=tuple(Lesson(**_read(path)) for path in sorted((folder / "lessons").glob("*.json"))),
        )
        for folder in sorted(CONTENT_DIR.iterdir(), reverse=True)  # n5 before n4
        if folder.is_dir()
    )
    ids = [lesson.id for course in courses for lesson in course.lessons]
    duplicates = sorted({lesson_id for lesson_id in ids if ids.count(lesson_id) > 1})
    if duplicates:
        raise ValueError(f"Duplicate lesson ids: {', '.join(duplicates)}")
    return courses


def find_lesson(lesson_id: str) -> tuple[Course, int] | None:
    """The lesson's course and its place in it."""
    for course in load_courses():
        for index, lesson in enumerate(course.lessons):
            if lesson.id == lesson_id:
                return course, index
    return None
