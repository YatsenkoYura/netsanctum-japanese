import asyncio
import re
import unittest
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.modules.japanese import services, srs
from app.modules.japanese.content import find_lesson, load_courses
from app.modules.japanese.decks import USUALLY_KANA, lesson_words, load_decks, load_spellings, load_words
from app.modules.japanese.examples import examples, words_in
from app.modules.japanese.kana import matches, to_hiragana
from app.modules.japanese.kanji_tasks import exercise_key, has_kanji, lesson_exercises, tested
from app.modules.japanese.models import (
    JapaneseCard,
    JapaneseExerciseResult,
    JapaneseLessonProgress,
    JapaneseStudyDay,
)
from app.modules.japanese.spelling import segments, task_view

# Hiragana, katakana and the long vowel mark.
KANA = re.compile(r"^[ぁ-ゖァ-ヺー]+$")


# Endings the lessons teach as rules: a new form of a known word is not a new word.
_ENDINGS = (
    ("ませんでした", ""), ("ましょう", ""), ("ました", ""), ("ません", ""), ("ます", ""),
    ("くなかった", "い"), ("かった", "い"), ("くない", "い"), ("く", "い"),
)  # fmt: skip


# The same holds for these after a known name or number.
_SUFFIXES = ("さん", "えん", "じ")


def _words(text: str) -> set[str]:
    found = set()
    for word in re.findall(r"[ぁ-ゖァ-ヺー]+", text):
        for suffix in _SUFFIXES:
            word = word.removesuffix(suffix) or word
        for ending, base in _ENDINGS:
            if word.endswith(ending) and len(word) > len(ending):
                word = word.removesuffix(ending) + base
                break
        found.add(word)
    return found


class _Session:
    """The async calls the services make, over a synchronous SQLite session."""

    def __init__(self, session: Session):
        self.session = session

    def add(self, instance):
        self.session.add(instance)

    async def commit(self):
        self.session.commit()

    async def execute(self, statement):
        return self.session.execute(statement)

    async def scalar(self, statement):
        return self.session.scalar(statement)


class KanaTests(unittest.TestCase):
    def test_typed_latin_matches_kana(self):
        for typed, answer in (
            ("kitte", "きって"),
            ("onna", "おんな"),
            ("konnbanwa", "こんばんは"),
            ("koohii", "コーヒー"),
            ("watashi wa gakusei desu", "わたし は がくせい です。"),
            ("hon o yomimasu", "ほん を よみます"),
            ("shashin", "しゃしん"),
        ):
            self.assertTrue(matches(typed, (answer,)), typed)

    def test_wrong_and_empty_answers_do_not_match(self):
        self.assertFalse(matches("kite", ("きって",)))
        self.assertFalse(matches("おばさん", ("おばあさん",)))
        self.assertFalse(matches("  ", ("あ",)))

    def test_typed_kanji_count_as_their_reading(self):
        spellings = load_spellings()
        for typed, answer in (
            ("私はロシア人です。", "わたし は ロシアじん です"),
            ("本を二冊買いました", "ほん を にさつ かいました"),
            ("九時", "くじ"),
            ("来ないでください", "こないで ください"),
            ("食べて", "たべて"),
        ):
            self.assertTrue(matches(typed, (answer,), spellings), typed)
        self.assertFalse(matches("飲んで", ("たべて",), spellings))

    def test_a_hint_is_given_only_where_the_writing_differs(self):
        words = {word.written: word.hiragana for word in load_words()}

        self.assertEqual("たべる", words["食べる"])
        self.assertEqual("こーひー", words["コーヒー"])
        self.assertEqual("", words["これ"])


class SpellingTests(unittest.TestCase):
    def test_known_words_are_shown_with_kanji_and_keep_their_reading(self):
        line = segments("こうえん へ さんぽ に いったり、 ほん を よんだり します。")

        self.assertEqual("公園 へ 散歩 に 行ったり、 本 を 読んだり します。", "".join(text for text, _ in line))
        self.assertIn(("公園", "こうえん"), line)

    def test_a_kanji_never_points_at_the_right_option(self):
        view = task_view("choice", "かえります →", "", "", ("かえいて", "かえて", "かえって"))

        self.assertEqual(["かえいて", "かえて", "かえって"], ["".join(t for t, _ in p) for _, p in view["options"]])

    def test_every_task_keeps_its_options_apart(self):
        for course in load_courses():
            for lesson in course.lessons:
                for e in lesson.exercises:
                    view = task_view(e.type, e.question, e.ja, e.model, e.options)
                    shown = ["".join(text for text, _ in pieces) for _, pieces in view["options"]]
                    self.assertEqual(len(set(e.options)), len(set(shown)), f"{lesson.id}: {shown}")


class KanjiTaskTests(unittest.TestCase):
    def test_every_n5_kanji_word_is_read_and_recognised(self):
        course = load_courses()[0]
        for index in range(2, len(course.lessons)):
            lesson = course.lessons[index]
            words = [w for w in lesson_words().get(lesson.id, ()) if tested(w)]
            if not lesson_words().get(lesson.id):
                continue
            tasks = lesson_exercises(course, index)[len(lesson.exercises) :]

            self.assertEqual(2 * len(words), len(tasks), lesson.id)
            for task in tasks:
                if task.kanji == "writing":
                    self.assertEqual(4, len(set(task.options)), task.question)
                else:
                    self.assertFalse(any(map(has_kanji, task.answers)), task.ja)
                    # The meaning would answer the task: it comes with the verdict.
                    self.assertNotIn(task.note, task.question)

    def test_words_written_in_kana_are_shown_so_and_not_tested(self):
        words = [word for word in load_words() if word.written in USUALLY_KANA]

        self.assertEqual(len(USUALLY_KANA), len({word.written for word in words}))
        for word in words:
            self.assertEqual(word.kana, word.shown)
            self.assertFalse(tested(word))

    def test_a_review_lesson_draws_on_its_block(self):
        course = load_courses()[0]
        index = next(i for i, lesson in enumerate(course.lessons) if lesson.id == "n5-practice-1")
        tasks = lesson_exercises(course, index)[len(course.lessons[index].exercises) :]

        self.assertTrue(any(task.kanji == "reading" for task in tasks))
        self.assertTrue(any(not task.kanji and not task.source for task in tasks))
        self.assertTrue(all(task.type != "listen" for task in tasks))

    def test_exercise_keys_are_unique_within_a_lesson(self):
        course = load_courses()[0]
        for index, lesson in enumerate(course.lessons):
            keys = [exercise_key(e) for e in lesson_exercises(course, index)]
            self.assertEqual(len(keys), len(set(keys)), lesson.id)


class ContentTests(unittest.TestCase):
    def test_every_exercise_accepts_its_own_answers(self):
        for course in load_courses():
            for lesson in course.lessons:
                for exercise in lesson.exercises:
                    if exercise.type == "choice":
                        continue
                    for answer in exercise.answers:
                        self.assertTrue(matches(answer, exercise.answers), f"{lesson.id}: {answer}")

    def test_japanese_in_lessons_has_no_kanji_or_latin(self):
        for course in load_courses():
            for lesson in course.lessons:
                phrases = [
                    *lesson.dialogue,
                    *lesson.vocabulary,
                    *(e for g in lesson.grammar for e in g.examples),
                    *(line for p in lesson.passages for line in p.lines),
                ]
                for phrase in phrases:
                    self.assertNotRegex(phrase.ja, r"[A-Za-zА-Яа-я一-龯]", f"{lesson.id}: {phrase.ja}")

    def test_passages_use_only_what_was_taught_before(self):
        for course in load_courses():
            taught: set[str] = set()
            for lesson in course.lessons:
                for word in lesson_words().get(lesson.id, ()):
                    card = f"write:{word.key}"
                    answers = next(c.answers for c in load_decks()["write"].cards if c.id == card)
                    taught.update(*map(_words, answers))
                examples = (e for g in lesson.grammar for e in g.examples)
                phrases = [*lesson.dialogue, *lesson.vocabulary, *examples]
                texts = [phrase.ja for phrase in phrases]
                texts += [paragraph for block in lesson.theory for paragraph in block.paragraphs]
                texts += [point.explanation for point in lesson.grammar]
                texts += [text for e in lesson.exercises for text in (e.question, *e.options, *e.answers)]
                taught.update(*map(_words, texts))
                for passage in lesson.passages:
                    for line in passage.lines:
                        self.assertEqual(set(), _words(line.ja) - taught, f"{lesson.id}: {line.ja}")

    def test_every_lesson_has_an_icon_for_the_course_map(self):
        for course in load_courses():
            for lesson in course.lessons:
                self.assertTrue(lesson.icon, lesson.id)

    def test_a_lesson_is_found_by_id(self):
        course, index = find_lesson("n5-watashi-wa-desu")

        self.assertEqual("n5-watashi-wa-desu", course.lessons[index].id)
        self.assertIsNone(find_lesson("missing"))


class DeckTests(unittest.TestCase):
    def test_card_ids_are_unique_and_fit_the_column(self):
        ids = [card.id for deck in load_decks().values() if not deck.lesson for card in deck.cards]

        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual(max(map(len, ids)), 64)

    def test_every_word_belongs_to_exactly_one_lesson(self):
        planned = [word.key for words in lesson_words().values() for word in words]
        lesson_ids = {lesson.id for course in load_courses() for lesson in course.lessons}

        self.assertCountEqual([word.key for word in load_words()], planned)
        self.assertLessEqual(set(lesson_words()), lesson_ids)

    def test_word_readings_are_written_in_kana(self):
        for card in load_decks()["words"].cards:
            self.assertRegex(card.speak, KANA, card.front)

    def test_writing_accepts_the_polite_form_and_synonyms(self):
        cards = {card.id: card for card in load_decks()["write"].cards}
        for card_id, answer in (
            ("write:食べる:たべる", "たべます"),
            ("write:帰る:かえる", "かえります"),
            ("write:いる:いる:2", "いります"),
            ("write:来る:くる", "きます"),
            ("write:良い:よい", "いい"),
        ):
            self.assertIn(answer, cards[card_id].answers)

    def test_every_kana_reading_is_accepted_in_latin(self):
        for card in load_decks()["hiragana"].cards:
            latin = card.reading.split(" · ")[1]
            self.assertTrue(matches(latin, card.answers), card.front)


class _DatabaseCase(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(
            engine,
            tables=[
                JapaneseLessonProgress.__table__,
                JapaneseCard.__table__,
                JapaneseExerciseResult.__table__,
                JapaneseStudyDay.__table__,
            ],
        )
        session = Session(engine)
        self.addCleanup(session.close)
        self.db = _Session(session)


class ProgressTests(_DatabaseCase):
    def test_marking_is_idempotent_and_per_user(self):
        async def scenario():
            await services.set_lesson_completed(self.db, 1, "n5-hiragana-a-ka", True)
            await services.set_lesson_completed(self.db, 1, "n5-hiragana-a-ka", True)
            self.assertEqual({"n5-hiragana-a-ka"}, await services.completed_lesson_ids(self.db, 1))
            self.assertEqual(set(), await services.completed_lesson_ids(self.db, 2))

            await services.set_lesson_completed(self.db, 1, "n5-hiragana-a-ka", False)
            self.assertEqual(set(), await services.completed_lesson_ids(self.db, 1))

        asyncio.run(scenario())


class ExerciseResultTests(_DatabaseCase):
    def test_the_last_answer_is_kept_per_user_and_lesson(self):
        now = datetime(2026, 1, 1, tzinfo=UTC)

        async def scenario():
            await services.save_exercise_result(self.db, 1, "a", "k", False, "x", now)
            await services.save_exercise_result(self.db, 1, "a", "k", True, "y", now)
            saved = await services.exercise_results(self.db, 1, "a")
            self.assertEqual([("k", True, "y")], [(k, r.correct, r.answer) for k, r in saved.items()])
            self.assertEqual({}, await services.exercise_results(self.db, 2, "a"))
            self.assertEqual({}, await services.exercise_results(self.db, 1, "b"))

        asyncio.run(scenario())


class ScheduleTests(unittest.TestCase):
    def test_a_miss_costs_some_steps_not_all(self):
        now = datetime(2026, 1, 1, tzinfo=UTC)

        self.assertEqual((6 - srs.SETBACK, now + srs.RETRY), srs.schedule(6, False, now))
        self.assertEqual((0, now + srs.RETRY), srs.schedule(1, False, now))

    def test_new_cards_slow_down_and_stop_with_a_backlog(self):
        self.assertEqual(12, services.new_allowance(12, services.SLOW_DOWN - 1))
        self.assertEqual(6, services.new_allowance(12, services.SLOW_DOWN))
        self.assertEqual(0, services.new_allowance(12, services.STOP_NEW))


class WordsInTests(unittest.TestCase):
    def test_a_line_names_its_words_and_not_its_particles(self):
        keys = words_in("わたし は まいあさ コーヒー を のみます。")

        self.assertIn("飲む:のむ", keys)
        self.assertIn("毎朝:まいあさ", keys)
        self.assertFalse(any(key.endswith(":は") for key in keys))


class ExampleTests(unittest.TestCase):
    def test_an_example_contains_its_word(self):
        words = {word.key: word for word in load_words()}
        self.assertGreater(len(examples()), len(words) // 2)
        for key, (pieces, translation) in examples().items():
            reading = "".join(reading or text for text, reading in pieces)
            # The stem: a verb or adjective may appear in another form, 勉強する as 勉強 します.
            kana = to_hiragana(words[key].kana)
            stem = kana[:-2] if kana.endswith("する") else kana[:-1]
            # 来る changes its stem: きました has no く.
            found = stem in to_hiragana(reading).replace(" ", "") or key in words_in(reading)
            self.assertTrue(found, key)
            self.assertTrue(translation, key)


class RepetitionTests(_DatabaseCase):
    def test_a_card_climbs_and_falls_back(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)

        async def scenario():
            answer = services.answer_card
            self.assertEqual(start + srs.RETRY, await answer(self.db, 1, "c", None, start))
            later = start + srs.RETRY
            due = await answer(self.db, 1, "c", True, later)
            self.assertEqual(later + srs.INTERVALS[1], due)
            # A repeated request before the card is due moves nothing.
            self.assertEqual(due, await answer(self.db, 1, "c", True, later))
            self.assertEqual(due + srs.RETRY, await answer(self.db, 1, "c", False, due))

        asyncio.run(scenario())

    def test_new_cards_are_limited_and_writing_waits_for_reading(self):
        decks = load_decks()
        start = datetime(2026, 1, 1, tzinfo=UTC)

        async def scenario():
            deck = decks["words"]
            for card in deck.cards[: deck.daily_new]:
                await services.answer_card(self.db, 1, card.id, None, start)
            started = await services.started_cards(self.db, 1)
            due, fresh, early = services.deck_queue(deck, started, start)
            self.assertEqual((0, 0, deck.daily_new), (len(due), len(fresh), len(early)))
            self.assertEqual([], services.deck_queue(decks["write"], started, start)[1])

            first = deck.cards[0].id
            moment = start
            for _ in range(srs.LEARNED):
                moment = await services.answer_card(self.db, 1, first, True, moment + timedelta(days=30))
            started = await services.started_cards(self.db, 1)
            fresh = services.deck_queue(decks["write"], started, moment)[1]
            self.assertEqual([decks["write"].cards[0].id], [card.id for card in fresh])

        asyncio.run(scenario())

    def test_a_known_word_skips_the_learning_steps(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)

        async def scenario():
            due = await services.answer_card(self.db, 1, "c", None, start, already_known=True)
            self.assertEqual(start + srs.INTERVALS[srs.KNOWN], due)
            self.assertEqual(srs.KNOWN, (await services.started_cards(self.db, 1))["c"].stage)

        asyncio.run(scenario())

    def test_a_word_is_new_learning_known_or_hard(self):
        word = load_words()[0]
        start = datetime(2026, 1, 1, tzinfo=UTC)

        async def scenario():
            self.assertEqual("new", services.word_status(word, {}))
            await services.answer_card(self.db, 1, f"read:{word.key}", None, start)
            self.assertEqual("learning", services.word_status(word, await services.started_cards(self.db, 1)))
            moment = start
            for _ in range(services.HARD):
                moment += timedelta(minutes=5)
                await services.answer_card(self.db, 1, f"read:{word.key}", False, moment)
            self.assertEqual("hard", services.word_status(word, await services.started_cards(self.db, 1)))

        asyncio.run(scenario())

    def test_a_miss_in_a_lesson_brings_a_far_card_back_soon(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)

        async def scenario():
            await services.answer_card(self.db, 1, "far", None, start, already_known=True)
            await services.answer_card(self.db, 1, "near", None, start)
            await services.pull_forward(self.db, 1, {"far", "near", "missing"}, start)
            started = await services.started_cards(self.db, 1)
            self.assertEqual(start + services.PULL, services._aware(started["far"].due_at))
            self.assertEqual(srs.KNOWN - 1, started["far"].stage)
            self.assertEqual(start + srs.RETRY, services._aware(started["near"].due_at))

        asyncio.run(scenario())

    def test_study_days_are_kept_once_and_only_near_today(self):
        now = datetime(2026, 1, 1, 12, tzinfo=UTC)

        async def scenario():
            for day in ("2026-01-01", "2026-01-01", "2025-12-31", "2020-01-01", "garbage", None):
                await services.record_day(self.db, 1, day, now)
            self.assertEqual(["2025-12-31", "2026-01-01"], await services.study_days(self.db, 1))
            self.assertEqual([], await services.study_days(self.db, 2))

        asyncio.run(scenario())

    def test_the_daily_sitting_starts_kana_only_once_begun(self):
        decks = load_decks()
        today = [decks[deck_id] for deck_id in ("hiragana", "words")]
        start = datetime(2026, 1, 1, tzinfo=UTC)

        async def scenario():
            fresh = services.today_queue(today, {}, start)[1]
            self.assertEqual({"words"}, {card.id.split(":")[0].replace("read", "words") for card in fresh})
            await services.answer_card(self.db, 1, decks["hiragana"].cards[0].id, None, start)
            started = await services.started_cards(self.db, 1)
            fresh = services.today_queue(today, started, start + timedelta(minutes=1))[1]
            self.assertTrue(any(card.id.startswith("hiragana:") for card in fresh))

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
