"""Exercises built from the word list: the kanji of a lesson's words, and the review lessons.

They follow the word list and the lessons without being written by hand.
"""

import re
from hashlib import sha256

from app.modules.japanese.content import Course, Exercise
from app.modules.japanese.decks import Word, lesson_words, load_words, n5_kanji

_KANJI = re.compile(r"[一-鿿々]")
# The first lessons teach the kana themselves.
_KANA_LESSONS = 2
# How many tasks a review lesson takes from its block, of each kind.
_REVIEW = 15
# Tasks about a text or a recording of another lesson make no sense away from it.
_TIED_TO_THEIR_LESSON = ("Текст:", "Запись:")


def has_kanji(text: str) -> bool:
    return bool(_KANJI.search(text))


def tested(word: Word) -> bool:
    """A word of N5 kanji that is ordinarily written with them."""
    signs = _KANJI.findall(word.shown)
    return bool(signs) and set(signs) <= n5_kanji()


def _mix(*parts: str) -> bytes:
    """An order that looks random and is the same on every visit: answers are checked by index."""
    return sha256(":".join(parts).encode()).digest()


def _reading(word: Word) -> Exercise:
    # Some spellings have more than one reading in the list: each of them is right.
    readings = [word.kana, *(other.kana for other in load_words() if other.shown == word.shown)]
    return Exercise(
        type="input",
        kanji="reading",
        # The meaning would let the word be recalled without reading it: it comes with the verdict.
        question="Напишите чтение каной",
        ja=word.shown,
        note=word.meaning,
        answers=tuple(dict.fromkeys(readings)),
    )


def _writing(word: Word) -> Exercise:
    others = [
        other
        for other in load_words()
        if tested(other) and other.shown != word.shown and other.kana != word.kana
    ]
    signs = set(_KANJI.findall(word.shown))
    # Look-alikes first: a shared kanji, then the same topic.
    others.sort(
        key=lambda other: (
            signs.isdisjoint(other.shown),
            other.topic != word.topic,
            _mix(word.key, other.shown),
        )
    )
    wrong = list(dict.fromkeys(other.shown for other in others))[:3]
    return Exercise(
        type="choice",
        kanji="writing",
        question=f"Как это пишется: «{word.meaning}»?",
        ja=word.kana,
        options=tuple(sorted([word.shown, *wrong], key=lambda option: _mix(word.key, option))),
        answers=(word.shown,),
    )


def _kanji_tasks(words) -> list[Exercise]:
    words = [word for word in words if tested(word)]
    return [*map(_reading, words), *map(_writing, words)]


def _block(course: Course, index: int) -> range:
    """The lessons since the previous review lesson."""
    start = index
    while start and lesson_words().get(course.lessons[start - 1].id):
        start -= 1
    return range(start, index)


def _review(course: Course, index: int) -> list[Exercise]:
    lesson_id = course.lessons[index].id
    block = [course.lessons[i] for i in _block(course, index) if i >= _KANA_LESSONS]
    grammar = [
        exercise
        for lesson in block
        for exercise in lesson.exercises
        # Textbook drills need their worked example, which stays in their lesson.
        if not exercise.source
        and exercise.type != "listen"
        and not exercise.audio
        and not exercise.question.startswith(_TIED_TO_THEIR_LESSON)
    ]
    words = [word for lesson in block for word in lesson_words().get(lesson.id, ())]
    readings = [task for task in _kanji_tasks(words) if task.kanji == "reading"]

    def pick(tasks):
        return sorted(tasks, key=lambda task: _mix(lesson_id, task.question, task.ja))[:_REVIEW]

    return pick(grammar) + pick(readings)


def lesson_exercises(course: Course, index: int) -> tuple[Exercise, ...]:
    """The lesson's own exercises followed by the generated ones: the page and the check share it."""
    lesson = course.lessons[index]
    if index < _KANA_LESSONS:
        return lesson.exercises
    words = lesson_words().get(lesson.id, ())
    generated = _kanji_tasks(words) if words else _review(course, index)
    return (*lesson.exercises, *generated)


def exercise_key(exercise: Exercise) -> str:
    """What a stored answer is kept under: it survives exercises being added or moved."""
    text = "\n".join((exercise.type, exercise.question, exercise.ja, exercise.answers[0]))
    return sha256(text.encode()).hexdigest()[:32]
