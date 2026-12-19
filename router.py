from datetime import UTC, datetime, timedelta
from hashlib import sha256

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.templates import templates
from app.modules.japanese import kana, services, srs
from app.modules.japanese.content import Course, Exercise, find_lesson, load_courses
from app.modules.japanese.decks import (
    TODAY,
    Card,
    Deck,
    lesson_words,
    load_decks,
    load_spellings,
    load_words,
)
from app.modules.japanese.examples import examples, words_in
from app.modules.japanese.kana import matches, to_hiragana
from app.modules.japanese.kanji_tasks import exercise_key, has_kanji, lesson_exercises
from app.modules.japanese.schemas import CardAnswer, CardResult, CardView, ExerciseAnswer, NextCard, Verdict
from app.modules.japanese.spelling import asks_reading, plain, segments, task_view

router = APIRouter()

# Broken material fails the image build here, not the first visit.
load_courses()
load_decks()


def _context(request: Request, user, **values) -> dict:
    return {"user": user, "lang": request.cookies.get("lang", "ru"), **values}


def _require_lesson(lesson_id: str) -> tuple[Course, int]:
    found = find_lesson(lesson_id)
    if not found:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return found


def _today() -> list[Deck]:
    return [load_decks()[deck_id] for deck_id in TODAY]


def _require_deck(deck_id: str) -> Deck:
    if deck_id == "today":
        cards = tuple(card for deck in _today() for card in deck.cards)
        return Deck("today", "Занятие на сегодня", "", cards, daily_new=0)
    deck = load_decks().get(deck_id)
    if not deck:
        raise HTTPException(status_code=404, detail="Deck not found")
    return deck


def _spell(course: Course, index: int, exercise: Exercise):
    # The first two lessons teach the kana themselves; a kanji task shown with readings answers itself.
    return plain if index < 2 or exercise.kanji else segments


def _expected(course: Course, index: int, exercise: Exercise) -> str:
    """The right answer as the task is written: with kanji where the task shows them."""
    answer = exercise.answers[0]
    if exercise.kanji != "reading" and not asks_reading(exercise.question):
        answer = "".join(text for text, _ in _spell(course, index, exercise)(answer))
    return f"{answer} — {exercise.note}" if exercise.note else answer


def _example(card: Card) -> dict:
    found = examples().get(card.id.split(":", 1)[1]) if card.id.startswith(("read:", "write:")) else None
    return {"example": list(found[0]), "example_ru": found[1]} if found else {}


def _queue(deck: Deck, started, now):
    if deck.id == "today":
        return services.today_queue(_today(), started, now)
    return services.deck_queue(deck, started, now)


def _card_view(card: Card, new: bool, row=None) -> CardView:
    typed = bool(card.answers) and not new
    # A typed question must not carry its own answer to the page.
    hidden = {"reading", "speak"} if typed else set()
    values = {
        name: "" if name in hidden else getattr(card, name)
        for name in ("front", "picture", "reading", "meaning", "topic", "speak")
    }
    # A word is read on request, and in hiragana: the page shows it after a tap on the word.
    if card.id.startswith("read:"):
        reading = to_hiragana(card.reading)
        values["reading"] = "" if reading == card.front else reading
    if typed and card.id.startswith(("hiragana:", "katakana:")):
        values["speak"] = ""
    # The example of a word to be recalled contains the word: it comes with the verdict.
    hard = bool(row and row.lapses >= services.HARD)
    return CardView(
        id=card.id, typed=typed, new=new, hard=hard, **values, **({} if typed else _example(card))
    )


def _typed_is_correct(card: Card, answer: str) -> bool:
    if card.id.startswith(("hiragana:", "katakana:")):
        # A kana card asks for a reading: copying the sign back is not one.
        if any("ぁ" <= char <= "ヿ" for char in answer):
            return False
        cyrillic = card.reading.split(" · ")[0]
        return answer.strip().lower() == cyrillic or matches(answer, card.answers)
    return matches(answer, card.answers, load_spellings())


# The kana table as it is printed: a row per consonant, a column per vowel, gaps where none exists.
_GOJUON = "あいうえお かきくけこ さしすせそ たちつてと なにぬねの はひふへほ まみむめも や-ゆ-よ らりるれろ わ---を ん----"


def _kana_map(deck_id: str, started) -> list[list[tuple[str, str]]]:
    """Each sign with how far it is learned: "", learning or known."""
    convert = kana.to_katakana if deck_id == "katakana" else (lambda text: text)
    rows = []
    for row in _GOJUON.split():
        cells = []
        for sound in row:
            if sound == "-":
                cells.append(("", ""))
                continue
            card = started.get(f"{deck_id}:{convert(sound)}")
            state = "" if card is None else "known" if card.stage >= srs.LEARNED else "learning"
            cells.append((convert(sound), state))
        rows.append(cells)
    return rows


def _word_of_the_day(started, now: datetime) -> dict | None:
    """A word being learned, the hard ones first; before any is begun, the first new one."""
    words = load_words()
    hard = [w for w in words if services.word_status(w, started) == "hard"]
    learning = [w for w in words if services.word_status(w, started) == "learning"]
    pool = hard or learning
    if pool:
        # The same word all day, another tomorrow.
        word = pool[int(sha256(now.date().isoformat().encode()).hexdigest(), 16) % len(pool)]
    else:
        word = next((w for found in lesson_words().values() for w in found if f"read:{w.key}" not in started), None)
    if word is None:
        return None
    found = examples().get(word.key)
    return {
        "word": word,
        "status": services.word_status(word, started),
        "example": found[0] if found else (),
        "example_ru": found[1] if found else "",
    }


def _blocks(course: Course) -> list[list]:
    """Lessons grouped up to and including each review lesson."""
    blocks, current = [], []
    for index, lesson in enumerate(course.lessons):
        current.append((index + 1, lesson))
        if not lesson_words().get(lesson.id) and index:
            blocks.append(current)
            current = []
    return blocks + ([current] if current else [])


@router.get("/japanese", response_class=HTMLResponse, include_in_schema=False)
async def japanese_dashboard(
    request: Request,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    completed = await services.completed_lesson_ids(db, user.id)
    started = await services.started_cards(db, user.id)
    now = datetime.now(UTC)
    words = {
        lesson_id: (sum(1 for word in found if f"read:{word.key}" in started), len(found))
        for lesson_id, found in lesson_words().items()
    }
    today_due, today_new, today_early = services.today_queue(_today(), started, now)
    today = {"due": len(today_due) + len(today_early), "new": len(today_new)}
    statuses = [services.word_status(word, started) for word in load_words()]
    soon = now + timedelta(days=1)
    stats = {
        "words": len(statuses),
        **{status: statuses.count(status) for status in ("learning", "known", "hard")},
        "coming": services.coming(_today(), started, now, soon),
        "days": await services.study_days(db, user.id),
    }
    decks = {}
    for deck in (deck for deck in load_decks().values() if not deck.lesson):
        due, fresh, early = services.deck_queue(deck, started, now)
        learned = sum(1 for card in deck.cards if card.id in started)
        decks[deck.id] = {"deck": deck, "due": len(due) + len(early), "new": len(fresh), "started": learned}
    courses = load_courses()
    lessons = [lesson for course in courses for lesson in course.lessons]
    next_lesson = next((lesson for lesson in lessons if lesson.id not in completed), None)
    return templates.TemplateResponse(
        request,
        "japanese_dashboard.html",
        _context(
            request,
            user,
            courses=courses,
            blocks={course.level: _blocks(course) for course in courses},
            completed=completed,
            decks=decks,
            words=words,
            today=today,
            stats=stats,
            next_lesson=next_lesson,
            word=_word_of_the_day(started, now),
            kana_maps={deck_id: _kana_map(deck_id, started) for deck_id in ("hiragana", "katakana")},
        ),
    )


@router.get("/japanese/study/{deck_id}", response_class=HTMLResponse, include_in_schema=False)
async def japanese_study(deck_id: str, request: Request, user=Depends(get_current_user)):
    return templates.TemplateResponse(
        request, "japanese_study.html", _context(request, user, deck=_require_deck(deck_id))
    )


@router.get("/japanese/words", response_class=HTMLResponse, include_in_schema=False)
async def japanese_words(
    request: Request,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    started = await services.started_cards(db, user.id)
    topics: dict[str, list] = {}
    counts = {"new": 0, "learning": 0, "known": 0, "hard": 0}
    for word in load_words():
        status = services.word_status(word, started)
        counts[status] += 1
        topics.setdefault(word.topic, []).append({"word": word, "status": status, **_example_of(word)})
    return templates.TemplateResponse(
        request, "japanese_words.html", _context(request, user, topics=topics, counts=counts)
    )


def _example_of(word) -> dict:
    found = examples().get(word.key)
    return {"example": found[0], "example_ru": found[1]} if found else {}


@router.get("/japanese/extra", response_class=HTMLResponse, include_in_schema=False)
async def japanese_extra(request: Request, user=Depends(get_current_user)):
    return templates.TemplateResponse(request, "japanese_extra.html", _context(request, user))


@router.get("/api/japanese/decks/{deck_id}/next", response_model=NextCard)
async def japanese_next_card(
    deck_id: str,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    deck = _require_deck(deck_id)
    started = await services.started_cards(db, user.id)
    due, fresh, early = _queue(deck, started, datetime.now(UTC))
    card = (due or fresh or early or [None])[0]
    unstarted = any(card.id not in started for card in deck.cards)
    return NextCard(
        due=len(due) + len(early),
        new=len(fresh),
        card=_card_view(card, card.id not in started, started.get(card.id)) if card else None,
        held_back=not fresh and unstarted and len(due) >= services.SLOW_DOWN,
    )


@router.post("/api/japanese/decks/{deck_id}/answer", response_model=CardResult)
async def japanese_answer_card(
    deck_id: str,
    answer: CardAnswer,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    card = next((card for card in _require_deck(deck_id).cards if card.id == answer.card_id), None)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    await services.record_day(db, user.id, answer.day, datetime.now(UTC))
    known = answer.known
    shown = {"reading": card.reading, "speak": card.speak, **_example(card)}
    if answer.typed is not None:
        known = _typed_is_correct(card, answer.typed)
        if not known:
            # Recorded by the next request: as a miss, or as known if it was a typo.
            return CardResult(correct=False, recorded=False, due_at=None, **shown)
    due_at = await services.answer_card(
        db, user.id, card.id, known, datetime.now(UTC), already_known=answer.already_known
    )
    return CardResult(correct=known, due_at=due_at, **shown)


@router.get("/japanese/lessons/{lesson_id}", response_class=HTMLResponse, include_in_schema=False)
async def japanese_lesson(
    lesson_id: str,
    request: Request,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    course, index = _require_lesson(lesson_id)
    completed = await services.completed_lesson_ids(db, user.id)
    started = await services.started_cards(db, user.id)
    words = [
        {
            "word": word,
            "started": f"read:{word.key}" in started,
        }
        for word in lesson_words().get(lesson_id, ())
    ]
    lesson = course.lessons[index]
    spell = plain if index < 2 else segments
    exercises = lesson_exercises(course, index)
    saved = await services.exercise_results(db, user.id, lesson_id)
    return templates.TemplateResponse(
        request,
        "japanese_lesson.html",
        _context(
            request,
            user,
            course=course,
            lesson=lesson,
            words=words,
            spell=spell,
            exercises=exercises,
            shown=[
                task_view(e.type, e.question, e.ja, e.model, e.options, _spell(course, index, e))
                for e in exercises
            ],
            expected=[_expected(course, index, e) for e in exercises],
            results=[saved.get(exercise_key(e)) for e in exercises],
            done=lesson_id in completed,
            previous_lesson=course.lessons[index - 1] if index else None,
            next_lesson=course.lessons[index + 1] if index + 1 < len(course.lessons) else None,
        ),
    )


@router.post("/api/japanese/lessons/{lesson_id}/check", response_model=Verdict)
async def japanese_check_exercise(
    lesson_id: str,
    answer: ExerciseAnswer,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    course, index = _require_lesson(lesson_id)
    exercises = lesson_exercises(course, index)
    if answer.index >= len(exercises):
        raise HTTPException(status_code=404, detail="Exercise not found")
    exercise = exercises[answer.index]
    if exercise.type == "choice":
        correct = answer.answer == exercise.answers[0]
    elif exercise.kanji == "reading" and has_kanji(answer.answer):
        # Copying the word back is not reading it.
        correct = False
    else:
        correct = matches(answer.answer, exercise.answers, load_spellings())
    now = datetime.now(UTC)
    await services.record_day(db, user.id, answer.day, now)
    if not correct:
        # The words of the right answer were not there when needed: their cards come back soon.
        text = f"{exercise.answers[0]} {exercise.ja if exercise.kanji == 'writing' else ''}"
        cards = {f"{side}:{key}" for key in words_in(text) for side in ("read", "write")}
        await services.pull_forward(db, user.id, cards, now)
    await services.save_exercise_result(
        db, user.id, lesson_id, exercise_key(exercise), correct, answer.answer, now
    )
    return Verdict(correct=correct, expected=_expected(course, index, exercise))


@router.post("/japanese/lessons/{lesson_id}/progress", include_in_schema=False)
async def japanese_lesson_progress(
    lesson_id: str,
    done: bool = Form(...),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _require_lesson(lesson_id)
    await services.set_lesson_completed(db, user.id, lesson_id, done)
    return RedirectResponse(f"/japanese/lessons/{lesson_id}", status_code=303)
