"""Cards for spaced repetition, built from the kana tables and the word list."""

from dataclasses import dataclass
from functools import lru_cache

from app.modules.japanese import kana
from app.modules.japanese.content import CONTENT_DIR


LESSON_DAILY_NEW = 20
# The decks one daily sitting goes through, in the order their new cards come.
TODAY = ("hiragana", "katakana", "words", "write")
# Their new cards join the daily sitting only once their own deck is begun: someone who reads
# kana already is not made to start them.
OPT_IN = frozenset({"hiragana", "katakana"})


@dataclass(frozen=True, slots=True)
class Card:
    id: str
    front: str
    picture: str = ""
    reading: str = ""
    meaning: str = ""
    # Accepted typed answers; empty means the learner judges themselves.
    answers: tuple[str, ...] = ()
    topic: str = ""
    speak: str = ""
    # The card that has to be learned before this one is offered.
    after: str | None = None


@dataclass(frozen=True, slots=True)
class Deck:
    id: str
    title: str
    description: str
    cards: tuple[Card, ...]
    daily_new: int
    # Set on the decks of one lesson, which the lesson page offers instead of the dashboard.
    lesson: str | None = None


# Words that have kanji but are ordinarily written in kana: pages show them so. The kanji still
# count when typed. Spellings are listed as words.txt gives them.
USUALLY_KANA = frozenset(
    "綺麗 美味しい 煙草 椅子 眼鏡 可愛い 丁度 真っ直ぐ 余り 色々 易しい 賑やか 温い 辺 飴 被る "
    "掛ける 差す 伯父さん 伯母さん お祖父さん お祖母さん お巡りさん 字引 一昨日 一昨年 明後日 夕べ "
    "石鹸 醤油 葉書".split()
)


@dataclass(frozen=True, slots=True)
class Word:
    written: str
    kana: str
    meaning: str
    picture: str
    topic: str
    key: str
    # Other answers that mean the same.
    also: tuple[str, ...] = ()

    @property
    def shown(self) -> str:
        """The word as a Japanese text would write it."""
        return self.kana if self.written in USUALLY_KANA else self.written

    @property
    def hiragana(self) -> str:
        """The reading in hiragana, or nothing when the word is written so already."""
        reading = kana.to_hiragana(self.kana)
        return "" if reading == self.shown else reading


def _lines(name: str):
    for line in (CONTENT_DIR / "n5" / name).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            yield line


@lru_cache(maxsize=1)
def load_words() -> tuple[Word, ...]:
    words, topic, seen = [], "", {}
    for line in _lines("words.txt"):
        if line.startswith("## "):
            topic = line[3:]
        elif not line.startswith("#"):
            written, reading, meaning, picture, *also = line.split("|")
            also = tuple(also[0].split(",")) if also else ()
            key = f"{written}:{reading}"
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 1:
                key = f"{key}:{seen[key]}"
            picture = "" if picture == "-" else picture
            words.append(Word(written, reading, meaning, picture, topic, key, also))
    return tuple(words)


# Verbs that look like the second group and conjugate as the first.
_FIRST_GROUP_RU = {"帰る", "入る", "走る", "知る", "切る"}
_I_OF_U = dict(zip("うくぐすつぬぶむる", "いきぎしちにびみり", strict=True))
# A second-group verb has a kana of the "i" or "e" row before る.
_BEFORE_RU = "いきぎしじちにひびぴみりえけげせぜてでねへべぺめれ"


def _polite(word: Word) -> str:
    """The ます form of a dictionary-form verb, which the lessons teach first."""
    verb = word.kana
    if verb.endswith("する"):
        return verb[:-2] + "します"
    if verb == "くる":
        return "きます"
    needs = word.meaning == "быть нужным"
    if verb.endswith("る") and verb[-2] in _BEFORE_RU and word.written not in _FIRST_GROUP_RU and not needs:
        return verb[:-1] + "ます"
    return verb[:-1] + _I_OF_U[verb[-1]] + "ます"


def _accepted(word: Word) -> tuple[str, ...]:
    answers = (word.kana, word.written, *word.also)
    if word.topic == "Глаголы":
        return (*answers, _polite(word))
    if word.topic == "Прилагательные на な и цвета":
        return (*answers, word.kana + "な")
    return answers


# Readings the word list does not spell out: counters, numbers, verb stems, names in the lessons.
_MORE_SPELLINGS = {
    "一": "いち いっ", "三": "さん", "四": "よん よ し", "六": "ろく ろっ", "七": "なな しち",
    "八": "はち はっ", "九": "きゅう く", "十": "じゅう じゅっ じっ とお", "百": "ひゃく びゃく ぴゃく",
    "千": "せん ぜん", "何": "なに なん", "時": "じ とき", "分": "ふん ぷん ぶん わ", "本": "ほん ぼん ぽん",
    "冊": "さつ", "枚": "まい", "匹": "ひき びき ぴき", "台": "だい", "円": "えん", "日": "にち ひ び",
    "人": "ひと じん にん り", "来": "き く こ", "行": "い おこな", "員": "いん", "語": "ご",
    "日本": "にほん", "東京": "とうきょう", "京都": "きょうと", "田中": "たなか",
    "専門": "せんもん", "歴史": "れきし",
}  # fmt: skip


@lru_cache(maxsize=1)
def load_spellings() -> dict[str, tuple[str, ...]]:
    """Kanji as typed by a Japanese keyboard, with the kana each may stand for."""
    found: dict[str, set[str]] = {}
    for word in load_words():
        written, reading = word.written, word.kana
        # Cut the shared kana ending, so that every inflected form is covered: 食べる gives 食 → た.
        while written and reading and written[-1] == reading[-1]:
            written, reading = written[:-1], reading[:-1]
        if written and reading:
            found.setdefault(written, set()).add(reading)
    for written, readings in _MORE_SPELLINGS.items():
        found.setdefault(written, set()).update(readings.split())
    return {written: tuple(sorted(readings)) for written, readings in found.items()}


@lru_cache(maxsize=1)
def lesson_words() -> dict[str, tuple[Word, ...]]:
    """The words each lesson introduces, in the order of ``plan.txt``."""
    by_written: dict[str, list[Word]] = {}
    for word in load_words():
        by_written.setdefault(word.written, []).append(word)
    plan = {}
    for line in _lines("plan.txt"):
        if not line.startswith("#"):
            lesson_id, written = line.split(": ", 1)
            plan[lesson_id] = tuple(word for item in written.split() for word in by_written[item])
    return plan


def _kana_deck(deck_id: str, title: str, convert) -> Deck:
    cards = []
    for sound, (latin, cyrillic) in kana.SOUNDS.items():
        symbol = convert(sound)
        cards.append(
            Card(
                id=f"{deck_id}:{symbol}",
                front=symbol,
                reading=f"{cyrillic} · {latin}",
                answers=(sound,),
                speak=symbol,
            )
        )
    return Deck(deck_id, title, "Видите знак — напишите, как он читается.", tuple(cards), daily_new=10)


def _word_decks() -> tuple[Deck, Deck]:
    read, write = [], []
    # New words come in the order the lessons introduce them.
    for word in (word for words in lesson_words().values() for word in words):
        read_id = f"read:{word.key}"
        read.append(
            Card(
                id=read_id,
                front=word.shown,
                picture=word.picture,
                reading=word.kana,
                meaning=word.meaning,
                topic=word.topic,
                speak=word.kana,
            )
        )
        write.append(
            Card(
                id=f"write:{word.key}",
                front="",
                picture=word.picture,
                reading=word.kana if word.shown == word.kana else f"{word.shown} · {word.kana}",
                meaning=word.meaning,
                answers=_accepted(word),
                topic=word.topic,
                speak=word.kana,
                after=read_id,
            )
        )
    return (
        Deck(
            "words",
            "Слова: понимать",
            "Японское слово → значение. Новые слова приходят по порядку уроков, 12 в день.",
            tuple(read),
            daily_new=12,
        ),
        Deck(
            "write",
            "Слова: вспоминать",
            "Картинка или значение → напишите слово (глагол — в любой из двух форм). Открывается по мере изучения первой колоды.",
            tuple(write),
            daily_new=12,
        ),
    )


def _lesson_decks(read: Deck, write: Deck):
    """The same cards again, one pair of decks per lesson, for learning a lesson's words at once."""
    for lesson_id, words in lesson_words().items():
        keys = {word.key for word in words}
        for deck, prefix, title in (
            (read, "lesson", "Слова урока: понимать"),
            (write, "lesson-write", "Слова урока: вспоминать"),
        ):
            cards = tuple(card for card in deck.cards if card.id.split(":", 1)[1] in keys)
            # A lesson may bring 40 words: started all in one day, they would all come back together.
            daily_new = min(len(cards), LESSON_DAILY_NEW)
            yield Deck(f"{prefix}-{lesson_id}", title, "", cards, daily_new, lesson_id)


@lru_cache(maxsize=1)
def n5_kanji() -> frozenset[str]:
    """The kanji JLPT N5 expects; words built only of them get kanji tasks."""
    return frozenset(line.split("|")[0] for line in _lines("kanji.txt") if not line.startswith("#"))


@lru_cache(maxsize=1)
def load_decks() -> dict[str, Deck]:
    decks = (
        _kana_deck("hiragana", "Хирагана", lambda text: text),
        _kana_deck("katakana", "Катакана", kana.to_katakana),
        *_word_decks(),
    )
    return {deck.id: deck for deck in (*decks, *_lesson_decks(*decks[2:4]))}
