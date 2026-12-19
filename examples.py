"""A sentence from the lessons for every word card, so that a word is seen in use."""

import re
from functools import lru_cache

from app.modules.japanese.content import load_courses
from app.modules.japanese.decks import lesson_words, load_words
from app.modules.japanese.spelling import _KANA_ONLY, _forms, segments

# Longer lines are hard to take in on a card.
_LONGEST = 40
_TOKENS = re.compile(r"[ 　、。？！：]+")


@lru_cache(maxsize=1)
def examples() -> dict[str, tuple[tuple[tuple[str, str], ...], str]]:
    """Word key -> (the sentence cut for display, its translation)."""
    lessons = [lesson for course in load_courses() for lesson in course.lessons]
    place = {lesson.id: index for index, lesson in enumerate(lessons)}
    phrases = []
    for index, lesson in enumerate(lessons):
        found = [
            *lesson.dialogue,
            *(example for point in lesson.grammar for example in point.examples),
            *(line for passage in lesson.passages for line in passage.lines),
        ]
        phrases += [(index, phrase) for phrase in found if len(phrase.ja) <= _LONGEST]
    by_token: dict[str, list] = {}
    for index, phrase in phrases:
        for token in set(_TOKENS.split(phrase.ja)):
            by_token.setdefault(token, []).append((index, phrase))

    words = load_words()
    sounds: dict[str, int] = {}
    for word in words:
        sounds[word.kana] = sounds.get(word.kana, 0) + 1
    taught = {word.key: place[lesson_id] for lesson_id, found in lesson_words().items() for word in found}
    result = {}
    for word in words:
        # A sound several words share, or one that is also a particle, would find the wrong word.
        if sounds[word.kana] > 1 or word.kana in _KANA_ONLY or len(word.kana) < 2:
            continue
        forms = {kana for kana, _ in _forms(word)} | {word.kana}
        found = {
            (index, phrase.ja): (index, phrase)
            for form in forms
            for index, phrase in by_token.get(form, ())
        }
        if not found:
            continue
        start = taught.get(word.key, 0)
        # From the word's own lesson on, where its neighbours are known too; the shortest of those.
        _, phrase = min(
            found.values(), key=lambda item: (item[0] < start, abs(item[0] - start), len(item[1].ja))
        )
        result[word.key] = (tuple(segments(phrase.ja)), phrase.ru)
    return result
