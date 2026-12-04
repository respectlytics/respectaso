"""What a word is, in every language the App Store serves.

Every place that cleans a keyword or splits text into words uses these, in
both editions. A word is a run of letters, combining marks and digits in any
script (Unicode categories L, M and N).

Two rules came before this one and both lost real words. An a-z rule
(aso_pro.constraints.clean_keyword until 2026-10-01) turned "produits
dérivés" into "produits drivs", which the App Store does not find, and
emptied every Japanese, Korean, Russian and Arabic keyword. Python's ``\\w``
leaves out combining marks, which cut Thai and Hindi words apart: "สวัสดี"
became "สว" and "สด".
"""

from __future__ import annotations

import unicodedata

# Apostrophes and hyphens people and AI models type, as the ones the App
# Store reads.
_APOSTROPHES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'", "`": "'",
                              "\u2010": "-", "\u2011": "-"})


def is_word_char(char: str) -> bool:
    """A letter, a combining mark or a digit, in any script."""
    return unicodedata.category(char)[0] in "LMN"


def is_letter(char: str) -> bool:
    """A letter or a combining mark, in any script: a word character that is
    not a digit."""
    return unicodedata.category(char)[0] in "LM"


def _lower(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").lower()


def tokenize_words(text: str, min_length: int = 1, *, letters_only: bool = False) -> list[str]:
    """The lowercase words of ``text``, in order.

    Anything that is not a word character separates words, so apostrophes
    and hyphens split ("l'anglais" gives "l" and "anglais", "well-being"
    gives "well" and "being"). ``letters_only`` leaves out every word with a
    digit in it ("mp3", "4k").
    """
    found, current = [], []
    for char in _lower(text):
        if is_word_char(char):
            current.append(char)
        elif current:
            found.append("".join(current))
            current = []
    if current:
        found.append("".join(current))
    return [
        word for word in found
        if len(word) >= min_length and (not letters_only or all(map(is_letter, word)))
    ]


# Letters whose accents fold away when names are matched (fold): Latin and
# Greek, by code point so that the JavaScript twin decides exactly alike.
# Every other script keeps its marks: Thai and Devanagari vowel signs are part
# of the word, and Cyrillic й, ї, ё are letters people type.
_FOLDED_RANGES = ((0x0041, 0x024F), (0x1E00, 0x1EFF), (0x0370, 0x03FF), (0x1F00, 0x1FFF))
# What lower() leaves that a person types another way: the German sharp s and
# the Greek final sigma. The JavaScript twin carries the same two.
_FOLD_SPELLINGS = {"\u00df": "ss", "\u03c2": "\u03c3"}


def _folds_marks(char: str) -> bool:
    code = ord(char)
    return any(lo <= code <= hi for lo, hi in _FOLDED_RANGES)


def _fold_pieces(text: str) -> list[str]:
    """What each character of ``text`` becomes in fold(), in order; a mark
    that folds away becomes "", ß becomes two letters."""
    pieces, base = [], ""
    for char in text or "":
        if unicodedata.category(char).startswith("M"):
            pieces.append("" if base and _folds_marks(base) else char)
            continue
        decomposed = unicodedata.normalize("NFD", char)
        base = decomposed[0]
        if _folds_marks(base):
            decomposed = "".join(c for c in decomposed if not unicodedata.category(c).startswith("M"))
        lowered = "".join(_FOLD_SPELLINGS.get(c, c) for c in decomposed.lower())
        pieces.append(unicodedata.normalize("NFC", lowered))
    return pieces


def fold(text: str) -> str:
    """``text`` as names are matched: lowercase, the accents of Latin and
    Greek letters gone, ß as "ss" and ς as σ. People type "παιχνιδια" and
    "calendario" for apps named "Παιχνίδια" and "Calendário", and the App
    Store answers both spellings with largely the same apps (live,
    2026-12-03; LOCAL_LANGUAGE_POPULARITY_PLAN.md). Twin:
    ``foldWithOrigin`` in static/js/keyword-highlight.js."""
    return "".join(_fold_pieces(text))


def fold_with_origin(text: str) -> tuple[str, list[int]]:
    """fold(text), and for each of its characters the index in ``text`` of
    the character it came from, so marks found in the folded text can be
    drawn on the letters as written."""
    folded, origin = [], []
    for index, piece in enumerate(_fold_pieces(text)):
        for char in piece:
            folded.append(char)
            origin.append(index)
    return "".join(folded), origin


def origin_span(text: str, origin: list[int], start: int, end: int) -> tuple[int, int]:
    """The span of ``text`` that the folded span (start, end) came from,
    marks that folded away after its last letter included."""
    first = origin[start]
    last = origin[end - 1] + 1
    while last < len(text) and unicodedata.category(text[last]).startswith("M") \
            and (end >= len(origin) or origin[end] > last):
        last += 1
    return first, last


def stands_alone(text: str, start: int, end: int) -> bool:
    """True when text[start:end] is not part of a longer word: no word
    character touches it on either side."""
    before = text[start - 1] if start > 0 else ""
    after = text[end] if end < len(text) else ""
    return not (before and is_word_char(before)) and not (after and is_word_char(after))


def has_phrase(text: str, phrase: str) -> bool:
    """True when ``phrase`` occurs in ``text`` as names are matched: inside
    a word as the lowercase spelling always did ("art" in "Start"), and,
    accents aside (fold), only as whole words. Folding exists to match
    "pocasi" with "Počasí"; it must not make the Turkish "aç" match the
    "ac" inside "Traffic Racer" (live, 2026-12-03)."""
    phrase = (phrase or "").strip()
    if not phrase:
        return False
    if phrase.lower() in (text or "").lower():
        return True
    folded_text, folded_phrase = fold(text), fold(phrase)
    start = folded_text.find(folded_phrase)
    while start != -1:
        if stands_alone(folded_text, start, start + len(folded_phrase)):
            return True
        start = folded_text.find(folded_phrase, start + 1)
    return False


def word_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of every word of ``text`` as written, for code that marks
    words in place (the title highlighter). The same words as
    ``tokenize_words``; its JavaScript twin is ``[\\p{L}\\p{M}\\p{N}]+``."""
    spans, start = [], None
    for index, char in enumerate(text or ""):
        if is_word_char(char):
            if start is None:
                start = index
        elif start is not None:
            spans.append((start, index))
            start = None
    if start is not None:
        spans.append((start, len(text)))
    return spans


def has_word(text: str) -> bool:
    """True when ``text`` holds at least one word character."""
    return any(is_word_char(char) for char in text or "")


def clean_keyword(text: str) -> str:
    """A keyword as RespectASO stores, scores and shows it.

    Lowercase; the letters, marks and digits of every script stay, and so
    do the symbols that are part of a search, because the App Store answers
    each spelling differently (live, 2026-10-02: "sp 500" shares 4 of the
    top 10 apps with "s&p 500", "c" none with "c++", "wifi" 6 with "wi-fi"):

    - ' & - . / between two word characters ("options d'achat", "s&p 500",
      "wi-fi", "node.js", "24/7");
    - + and # right after a word ("c++", "c#", "disney+").

    Every other character goes without leaving a space (quotes, a trailing
    period, list markers, emoji, an "&" on its own, which would count as a
    word), and runs of spaces become one.
    """
    text = _lower(text).strip().translate(_APOSTROPHES)
    kept = [char for index, char in enumerate(text)
            if is_word_char(char) or char.isspace() or _part_of_a_word(text, index)]
    return " ".join("".join(kept).split())


_JOINERS = "'&-./"
_SUFFIXES = "+#"


def _part_of_a_word(text: str, index: int) -> bool:
    char = text[index]
    before = text[index - 1] if index > 0 else ""
    after = text[index + 1] if index + 1 < len(text) else ""
    if char in _JOINERS and before and after and is_word_char(before) and is_word_char(after):
        return True
    if char in _SUFFIXES:
        run_start = index
        while run_start > 0 and text[run_start - 1] == char:
            run_start -= 1
        return run_start > 0 and is_word_char(text[run_start - 1])
    return False
