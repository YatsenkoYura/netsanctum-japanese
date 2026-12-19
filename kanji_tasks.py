"""Exercises that cannot be done without reading the kanji of a lesson's words.

They are built from the word list, so they follow it without being written by hand.
"""

import re
from hashlib import sha256

from app.modules.japanese.content import Course, Exercise
from app.modules.japanese.decks import Word, lesson_words, load_words

_KANJI = re.compile(r"[一-鿿々]")
# The first lessons teach the kana themselves.
_KANA_LESSONS = 2


def has_kanji(text: str) -> bool:
    return bool(_KANJI.search(text))


def _mix(*parts: str) -> bytes:
    """An order that looks random and is the same on every visit: answers are checked by index."""
    return sha256(":".join(parts).encode()).digest()


def _reading(word: Word) -> Exercise:
    # Some spellings have more than one reading in the list: each of them is right.
    readings = [word.kana, *(other.kana for other in load_words() if other.written == word.written)]
    return Exercise(
        type="input",
        kanji="reading",
        question=f"Напишите чтение каной: «{word.meaning}»",
        ja=word.written,
        answers=tuple(dict.fromkeys(readings)),
    )


def _writing(word: Word) -> Exercise:
    others = [
        other
        for other in load_words()
        if has_kanji(other.written) and other.written != word.written and other.kana != word.kana
    ]
    signs = set(_KANJI.findall(word.written))
    # Look-alikes first: a shared kanji, then the same topic.
    others.sort(
        key=lambda other: (
            signs.isdisjoint(other.written),
            other.topic != word.topic,
            _mix(word.key, other.written),
        )
    )
    wrong = list(dict.fromkeys(other.written for other in others))[:3]
    return Exercise(
        type="choice",
        kanji="writing",
        question=f"Как это пишется: «{word.meaning}»?",
        ja=word.kana,
        options=tuple(sorted([word.written, *wrong], key=lambda option: _mix(word.key, option))),
        answers=(word.written,),
    )


def lesson_exercises(course: Course, index: int) -> tuple[Exercise, ...]:
    """The lesson's own exercises followed by the kanji ones: the page and the check share it."""
    lesson = course.lessons[index]
    if index < _KANA_LESSONS:
        return lesson.exercises
    words = [word for word in lesson_words().get(lesson.id, ()) if has_kanji(word.written)]
    return (*lesson.exercises, *map(_reading, words), *map(_writing, words))
