"""A sentence from the lessons for every word card, so that a word is seen in use."""

import re
from functools import lru_cache

from app.modules.japanese.content import load_courses
from app.modules.japanese.decks import lesson_words, load_words
from app.modules.japanese.spelling import _KANA_ONLY, _forms, segments

# Longer lines are hard to take in on a card.
_LONGEST = 40
_TOKENS = re.compile(r"[ 　、。？！：]+")


def _clear(words) -> list:
    """Words a kana token names without doubt: no shared sound, no particle."""
    sounds: dict[str, int] = {}
    for word in words:
        sounds[word.kana] = sounds.get(word.kana, 0) + 1
    return [w for w in words if sounds[w.kana] == 1 and w.kana not in _KANA_ONLY and len(w.kana) > 1]


@lru_cache(maxsize=1)
def _by_form() -> dict[str, str]:
    found = {}
    for word in _clear(load_words()):
        for form in {kana for kana, _ in _forms(word)} | {word.kana}:
            found.setdefault(form, word.key)
    return found


def words_in(text: str) -> set[str]:
    """The keys of the words a kana line uses."""
    return {_by_form()[token] for token in _TOKENS.split(text) if token in _by_form()}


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

    taught = {word.key: place[lesson_id] for lesson_id, found in lesson_words().items() for word in found}
    result = {}
    # A sound several words share, or one that is also a particle, would find the wrong word.
    for word in _clear(load_words()):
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
