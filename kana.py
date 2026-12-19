"""Kana tables, readings and lenient comparison of typed answers."""

import re
import unicodedata

# hiragana: (Hepburn, Polivanov)
_BASE = """
あ a а|い i и|う u у|え e э|お o о
か ka ка|き ki ки|く ku ку|け ke кэ|こ ko ко
さ sa са|し shi си|す su су|せ se сэ|そ so со
た ta та|ち chi ти|つ tsu цу|て te тэ|と to то
な na на|に ni ни|ぬ nu ну|ね ne нэ|の no но
は ha ха|ひ hi хи|ふ fu фу|へ he хэ|ほ ho хо
ま ma ма|み mi ми|む mu му|め me мэ|も mo мо
や ya я|ゆ yu ю|よ yo ё
ら ra ра|り ri ри|る ru ру|れ re рэ|ろ ro ро
わ wa ва|を wo о|ん n н
"""
_VOICED = """
が ga га|ぎ gi ги|ぐ gu гу|げ ge гэ|ご go го
ざ za дза|じ ji дзи|ず zu дзу|ぜ ze дзэ|ぞ zo дзо
だ da да|ぢ ji дзи|づ zu дзу|で de дэ|ど do до
ば ba ба|び bi би|ぶ bu бу|べ be бэ|ぼ bo бо
ぱ pa па|ぴ pi пи|ぷ pu пу|ぺ pe пэ|ぽ po по
"""


def _table(source: str) -> dict[str, tuple[str, str]]:
    cells = (cell.split() for line in source.split("\n") for cell in line.split("|") if cell.strip())
    return {kana: (latin, cyrillic) for kana, latin, cyrillic in cells}


BASIC = _table(_BASE)
VOICED = _table(_VOICED)

_SMALL = {"ゃ": ("a", "я"), "ゅ": ("u", "ю"), "ょ": ("o", "ё")}
_CYRILLIC_STEM = {
    "き": "к", "ぎ": "г", "し": "с", "じ": "дз", "ち": "т", "に": "н",
    "ひ": "х", "び": "б", "ぴ": "п", "み": "м", "り": "р",
}  # fmt: skip


def _combinations() -> dict[str, tuple[str, str]]:
    found = {}
    for head, stem in _CYRILLIC_STEM.items():
        latin = (BASIC | VOICED)[head][0][:-1]
        for small, (vowel, cyrillic) in _SMALL.items():
            joint = "" if head in "しじち" else "y"
            found[head + small] = (latin + joint + vowel, stem + cyrillic)
    return found


COMBINED = _combinations()
SOUNDS = BASIC | VOICED | COMBINED

# Spellings met in loanwords only.
_FOREIGN = {
    "ふぁ": ("fa", "фа"), "ふぃ": ("fi", "фи"), "ふぇ": ("fe", "фэ"), "ふぉ": ("fo", "фо"),
    "てぃ": ("ti", "ти"), "でぃ": ("di", "ди"), "しぇ": ("she", "сэ"), "ちぇ": ("che", "тэ"),
    "じぇ": ("je", "дзэ"), "うぃ": ("wi", "ви"), "うぇ": ("we", "вэ"),
}  # fmt: skip
_READINGS = SOUNDS | _FOREIGN

_LATIN = {latin: kana for kana, (latin, _) in reversed(list(_READINGS.items()))}
_LATIN |= {
    "si": "し", "ti": "ち", "tu": "つ", "hu": "ふ", "zi": "じ", "di": "ぢ", "du": "づ",
    "o": "お", "wo": "を", "nn": "ん", "sya": "しゃ", "syu": "しゅ", "syo": "しょ",
    "tya": "ちゃ", "tyu": "ちゅ", "tyo": "ちょ", "zya": "じゃ", "zyu": "じゅ", "zyo": "じょ",
    "-": "ー",
}  # fmt: skip


def to_hiragana(text: str) -> str:
    return "".join(chr(ord(char) - 0x60) if "ァ" <= char <= "ヶ" else char for char in text)


def to_katakana(text: str) -> str:
    return "".join(chr(ord(char) + 0x60) if "ぁ" <= char <= "ゖ" else char for char in text)


def romaji_to_hiragana(text: str) -> str:
    """Convert Latin typing; what cannot be read is left as it was."""
    result, position, text = [], 0, text.lower()
    while position < len(text):
        rest = text[position:]
        if len(rest) > 1 and rest[0] == rest[1] and rest[0] in "kstpgzdbcfhjmr":
            result.append("っ")
            position += 1
            continue
        if rest.startswith("tch"):
            result.append("っ")
            position += 1
            continue
        # "n'" and a lone n before a consonant are ん; "nn" before a vowel is ん + な.
        if rest[0] == "n" and (len(rest) == 1 or rest[1] not in "aiueoy"):
            result.append("ん")
            position += (
                2 if rest[1:2] == "'" or (rest[1:2] == "n" and rest[2:3] not in tuple("aiueoy")) else 1
            )
            continue
        for size in (3, 2, 1):
            kana = _LATIN.get(rest[:size])
            if kana:
                result.append(kana)
                position += size
                break
        else:
            result.append(rest[0])
            position += 1
    return "".join(result)


def _units(hiragana: str):
    position = 0
    while position < len(hiragana):
        size = 2 if hiragana[position : position + 2] in _READINGS else 1
        yield hiragana[position : position + size]
        position += size


def _word_to_cyrillic(word: str) -> str:
    result, double = "", False
    for unit in _units(to_hiragana(word)):
        if unit == "っ":
            double = True
            continue
        if unit == "ー":
            result += result[-1:]
            continue
        reading = _READINGS.get(unit, (unit, unit))[1]
        if double:
            reading = reading[0] + reading
            double = False
        if unit == "い" and result.endswith(("а", "э", "о", "у")):
            reading = "й"
        elif unit == "う" and result.endswith(("о", "ё")):
            reading = "о"
        elif reading[0] in "аиуэояюё" and result.endswith("н"):
            result += "ъ"
        elif reading[0] in "бпм" and result.endswith("н"):
            result = result[:-1] + "м"
        result += reading
    return result


# Words whose spelling and sound part ways; particles are written as separate words.
_SPOKEN = {
    "は": "ва", "へ": "э", "を": "о", "では": "дэ ва", "には": "ни ва",
    "こんにちは": "конничива", "こんばんは": "комбанва", "です": "дэс",
}  # fmt: skip


def transcribe(text: str) -> str:
    """Polivanov transcription of spaced kana: ``わたし は`` -> ``ватаси ва``."""
    words = []
    for word in text.split():
        core = word.rstrip("。、？！?!.,")
        tail = word[len(core) :].translate(str.maketrans("。、？！", ".,?!"))
        spoken = _SPOKEN.get(core) or _word_to_cyrillic(core)
        # The final vowel of the polite ending is not heard.
        if core.endswith("ます"):
            spoken = spoken.removesuffix("у")
        words.append(spoken + tail)
    return " ".join(words)


_IGNORED = str.maketrans("", "", " 　。、？！?!.,・「」~〜")


def _expand_long(text: str) -> str:
    """コーヒー -> こおひい, so that typed "koohii" matches."""
    result = ""
    for char in text:
        if char == "ー" and result:
            latin = _READINGS.get(result[-1], ("", ""))[0]
            char = {"a": "あ", "i": "い", "u": "う", "e": "え", "o": "お"}.get(latin[-1:], char)
        result += char
    return result


def _fold(text: str) -> str:
    return _expand_long(to_hiragana(text.translate(_IGNORED)))


def _spelled(typed: str, spellings: dict[str, tuple[str, ...]]) -> re.Pattern[str]:
    """A pattern of every kana reading of the typed text, longest spelling first."""
    longest = max(map(len, spellings), default=0)
    pattern, position = "", 0
    while position < len(typed):
        for size in range(min(longest, len(typed) - position), 0, -1):
            readings = spellings.get(typed[position : position + size])
            if readings:
                pattern += f"(?:{'|'.join(re.escape(_fold(reading)) for reading in readings)})"
                position += size
                break
        else:
            pattern += re.escape(typed[position])
            position += 1
    return re.compile(pattern)


def matches(
    typed: str, accepted: tuple[str, ...], spellings: dict[str, tuple[str, ...]] | None = None
) -> bool:
    """Whether typed kana or romaji is one of the accepted kana spellings.

    ``spellings`` maps kanji to their readings, so that ordinary Japanese input counts too.
    """
    typed = unicodedata.normalize("NFKC", typed).strip().lower()
    if not typed:
        return False
    if not any("a" <= char <= "z" for char in typed):
        folded = {_fold(answer) for answer in accepted}
        if _fold(typed) in folded:
            return True
        if not spellings:
            return False
        pattern = _spelled(_fold(typed), spellings)
        return any(pattern.fullmatch(answer) for answer in folded)
    # Latin typing follows the sound, so particles may arrive as wa, o and e.
    loose = str.maketrans("はをへぢづ", "わおえじず")
    # Particles are converted word by word, or "n a..." would fuse across a space.
    converted = "".join(romaji_to_hiragana(word) for word in typed.split())
    return _fold(converted).translate(loose) in {_fold(answer).translate(loose) for answer in accepted}
