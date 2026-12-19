"""Show the course's kana lines in ordinary Japanese writing, keeping the reading of every word.

The material is written in kana, which is what answers and speech use. For display, words the
list knows get their kanji. A spelling that could be read two ways stays in kana.
"""

import re
from functools import lru_cache

from app.modules.japanese.decks import Word, _polite, load_words
from app.modules.japanese.kana import to_hiragana

# Usually written in kana, or colliding with a particle or another everyday word.
_KANA_ONLY = {
    "いる", "ある", "する", "やる", "いい", "よい", "なる", "はし", "きる", "かぜ", "あく", "あつい",
    "はやい", "ひく", "とる", "は", "と", "に", "へん", "せ", "もん", "かた", "よく", "あまり", "うち",
    "え", "した", "いえ", "かった",
}  # fmt: skip
# Same sound as a commoner word of this course: left out, so that the other one is shown.
_RARER = {"描く", "鼻", "飴", "吹く", "呼ぶ"}
_EXTRA = {
    "なに": "何", "なん": "何", "なんじ": "何時", "にほんじん": "日本人", "ちゅうごくじん": "中国人",
    "かんこくじん": "韓国人", "ちゅうごく": "中国", "かんこく": "韓国", "にほん": "日本",
    "ちゅうごくご": "中国語", "かんこくご": "韓国語", "とうきょう": "東京", "きょうと": "京都",
    "たなか": "田中", "たなかさん": "田中さん", "ほんださん": "本田さん", "かいしゃいん": "会社員", "いっしょ": "一緒", "せんもん": "専門", "れきし": "歴史",
    "しゅうまつ": "週末", "はを": "歯を",
    "あのひと": "あの人", "でんわばんごう": "電話番号",
}  # fmt: skip
_NUMBERS = (
    "いち:一 に:二 さん:三 よ:四 ご:五 ろく:六 しち:七 はち:八 く:九 "
    "じゅう:十 じゅういち:十一 じゅうに:十二"
)
_PRICES = (
    "ご:五 じゅう:十 ごじゅう:五十 さんじゅう:三十 ひゃく:百 にひゃく:二百 さんびゃく:三百 ごひゃく:五百 "
    "ろっぴゃく:六百 はっぴゃく:八百 せん:千 にせん:二千 さんぜん:三千 はっせん:八千 いちまん:一万 "
    "ななせん:七千 ななまん:七万 じゅうまん:十万"
)
# Months, hours as a span and times: the readings that differ from the plain number are spelled out.
_COUNTED = (
    "いちがつ:一月 にがつ:二月 さんがつ:三月 しがつ:四月 ごがつ:五月 ろくがつ:六月 しちがつ:七月 "
    "はちがつ:八月 くがつ:九月 じゅうがつ:十月 じゅういちがつ:十一月 じゅうにがつ:十二月 "
    "いちじかん:一時間 にじかん:二時間 さんじかん:三時間 よじかん:四時間 ごじかん:五時間 "
    "にかい:二回 さんかい:三回 よんかい:四回 ごかい:五回 にしゅうかん:二週間 さんしゅうかん:三週間"
)
_VERB_TAILS = ("ます", "ました", "ません", "ませんでした", "ましょう", "ながら", "たい", "たくない", "たかった")
# Dictionary ending: the kana of its "i" row, of its "a" row, and the て form.
_GODAN = {
    "う": ("い", "わ", "って"), "つ": ("ち", "た", "って"), "る": ("り", "ら", "って"),
    "む": ("み", "ま", "んで"), "ぶ": ("び", "ば", "んで"), "ぬ": ("に", "な", "んで"),
    "く": ("き", "か", "いて"), "ぐ": ("ぎ", "が", "いで"), "す": ("し", "さ", "して"),
}  # fmt: skip


def _forms(word: Word):
    """Every (kana, written) form of a word that the lessons may use."""
    kana, written = word.kana, word.written
    if word.topic == "Глаголы":
        polite = _polite(word)
        if kana.endswith("する"):
            stems, te = [("し", "し")], ("して", "して")
            base = (kana[:-2], written[:-2])
            yield base
        elif kana == "くる":
            yield from (("くる", "来る"), *(("こ" + tail, "来" + tail) for tail in ("ない", "なくて", "なければ", "なくても")))
            stems, te, base = [("き", "来")], ("きて", "来て"), ("", "")
        elif polite == kana[:-1] + "ます":
            stems, te, base = [("", "")], ("て", "て"), (kana[:-1], written[:-1])
            yield kana, written
            for tail in ("ない", "なかった", "なくて", "ないで", "なければ", "なくては", "なくても"):
                yield base[0] + tail, base[1] + tail
        else:
            i, a, te_tail = _GODAN[kana[-1]]
            base = (kana[:-1], written[:-1])
            stems, te = [(i, i)], (te_tail, te_tail)
            yield kana, written
            for tail in ("ない", "なかった", "なくて", "ないで", "なければ", "なくては", "なくても"):
                yield base[0] + a + tail, base[1] + a + tail
        for reading, shown in stems:
            for tail in _VERB_TAILS:
                yield base[0] + reading + tail, base[1] + shown + tail
        past = te[0][:-1] + ("た" if te[0].endswith("て") else "だ")
        for tail in (te[0], past, past + "り", past + "ら"):
            yield base[0] + tail, base[1] + tail
    elif word.topic == "Прилагательные на い" and kana.endswith("い"):
        for tail in ("い", "くない", "かった", "くなかった", "く", "くて"):
            yield kana[:-1] + tail, written[:-1] + tail
    else:
        yield kana, written


@lru_cache(maxsize=1)
def _table() -> dict[str, str]:
    found: dict[str, set[str]] = {}
    for word in load_words():
        if word.kana in _KANA_ONLY or word.written in _RARER or word.shown == word.kana:
            continue
        for kana, written in _forms(word):
            found.setdefault(kana, set()).add(written)
    table = {
        kana: next(iter(spellings))
        for kana, spellings in found.items()
        if len(spellings) == 1 and kana not in _KANA_ONLY
    }
    # 行って and 言って sound alike; the neighbours decide, in _choose.
    for ambiguous in ("いって", "いった", "いったり", "いったら"):
        table.pop(ambiguous, None)
    table.update(_EXTRA)
    for pairs, counter, sign in ((_NUMBERS, "じ", "時"), (_PRICES, "えん", "円")):
        for reading, shown in (pair.split(":") for pair in pairs.split()):
            table[reading + counter] = shown + sign
    table.update(pair.split(":") for pair in _COUNTED.split())
    return {kana: written for kana, written in table.items() if kana != written}


def _choose(word: str, before: str, previous: str, following: str, tail: str) -> str:
    if word in ("よんで", "よんだ", "よんだり"):
        # 読んで or 呼んで: a friend is called, anything else here is read.
        return "呼" + word[1:] if before == "ともだち" else "読" + word[1:]
    if word == "はん" and previous.endswith("じ"):
        return "半"
    if word in ("いって", "いった", "いったり", "いったら"):
        if previous in ("へ", "に"):
            return "行" + word[1:]
        return "言" + word[1:] if previous == "もういちど" else word
    if word == "した" and previous == "の" and following in ("に", "です", "の"):
        return "下"
    if word == "いえ" and "、" not in tail:
        return "家"
    if word == "え" and following == "を":
        return "絵"
    if word == "は" and following == "を":
        return "歯"
    shown = _table().get(word, word)
    # Pictures are drawn and photographs are taken with kanji of their own.
    if previous == "を" and before == "え" and shown.startswith("書"):
        return "描" + shown[1:]
    if previous == "を" and before == "しゃしん" and shown.startswith("取"):
        return "撮" + shown[1:]
    if previous == "を" and before == "しゃしん" and word.startswith("と"):
        return "撮" + word[1:]
    return shown


def segments(line: str) -> list[tuple[str, str]]:
    """The line cut into (text, reading) pieces; the reading is empty where the text reads itself."""
    parts = re.findall(r"[ぁ-ゖァ-ヺー]+|[^ぁ-ゖァ-ヺー]+", line)
    words = [index for index, part in enumerate(parts) if re.match(r"[ぁ-ゖァ-ヺー]", part)]
    result = [(part, "") for part in parts]
    for position, index in enumerate(words):
        word = parts[index]
        previous = parts[words[position - 1]] if position else ""
        following = parts[words[position + 1]] if position + 1 < len(words) else ""
        tail = parts[index + 1] if index + 1 < len(parts) else ""
        # A gap to fill is part of the word next to it: leave such a piece alone.
        if "＿" in tail[:1] or (index and parts[index - 1].endswith("＿")):
            continue
        before = parts[words[position - 2]] if position > 1 else ""
        shown = _choose(word, before, previous, following, tail)
        reading = to_hiragana(word)
        result[index] = (shown, "" if shown == reading else reading)
    return result


def plain(text: str) -> list[tuple[str, str]]:
    """The line as it is written: for the kana lessons and for tasks that ask about kana."""
    return [(text, "")]


# Tasks about how something is read or said: a kanji would answer them.
_ASKS_READING = re.compile(r"Как читается|Как сказать|каной|штук|\d")


def asks_reading(question: str) -> bool:
    return bool(_ASKS_READING.search(question))


def task_view(
    kind: str, question: str, ja: str, model: str, options: tuple[str, ...], spell=segments
) -> dict:
    """Everything an exercise shows, in ordinary writing where that does not give the answer away."""
    if asks_reading(question):
        question_spell = option_spell = plain
    else:
        question_spell = option_spell = spell
        shown = [option_spell(option) for option in options]
        # Single words: a kanji on some of them would point at the right one, so it is all or none.
        if (
            kind == "choice"
            and not any(" " in option for option in options)
            and not all(any(reading for _, reading in pieces) for pieces in shown)
        ):
            option_spell = plain
    return {
        "question": question_spell(question),
        "ja": spell(ja),
        "model": spell(model),
        "options": [(option, option_spell(option)) for option in options],
    }
