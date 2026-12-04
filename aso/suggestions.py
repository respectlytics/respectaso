"""The App Store's own search suggestions (STORE_SCALE_POPULARITY_PLAN.md,
section 8).

The App Store completes what a person types from what people search, but it
offers only a handful of suggestions, mostly app names, so a real but rare
phrase ("call options") often gets none. Gibberish gets none at all: the
iTunes Search API still returns apps for such a
phrase (unrelated ones), and the estimate read them as demand: on
2026-12-04 "qwzxpl" scored 33 in the US because Apple returned QQ.

Measured on seen data before the sixth study was registered: random
letters, keyboard mash, two made-up words and real words with an invented
suffix got no completion in 182 of 182 cases; 1 of 370 terms in Apple's
own lists got none ("ome tv", Austria). The sixth study then passed every
registered gate on ten unseen storefronts (plan section 9), and the guard
shipped in 3.3.0. In 3.3.1 (plan section 11) a phrase of several words the
suggestions do not complete passes when each word appears whole in its own
suggestions, and a keyword that still fails gets the lowest popularity
(services.POPULARITY_FLOOR) instead of none: on 2026-12-04, 173 of the
owner's 176 US keywords and 120 of 120 phrases from real app names passed,
0 of 40 random letters and keyboard mash did. ``completion`` is asked once
per keyword, storefront and day, beside the day's App Store search
(aso/day_reads.py). Apple's own value for a listed term always wins.

A storefront answers only under its own id (aso/countries.py ``storefront``,
each verified), and an unknown id answers an empty list like a phrase with
no completion; so an empty list counts only when the storefront still
completes a single letter that day (``_answers``), and any failure leaves
the estimate as it is. Tests never ask Apple: the test runner sets
RESPECTASO_NO_SUGGESTIONS, and ``completion`` then answers None.
"""

from __future__ import annotations

import os
import plistlib
import threading
from datetime import UTC, date, datetime

import requests

from .words import fold, tokenize_words

SUGGESTIONS_URL = "https://search.itunes.apple.com/WebObjects/MZSearchHints.woa/wa/hints"
# One attempt, briefly: the day's search has already waited its turn, and a
# missing answer only leaves the estimate as it is.
SUGGESTIONS_TIMEOUT = 5
# The prefix every verified storefront completes (build/popularity_study7):
# a storefront that does not, that day, is not read as "no completion".
HEALTH_PREFIX = "a"


def _words(text: str) -> list[str]:
    return tokenize_words(fold((text or "").replace("’", "'").replace("‘", "'")))


def _singular(word: str) -> str:
    """The word without a plural s ("options" and "option" are one word to
    the App Store's search); "glass" and short words stay as they are."""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def offers_completion(phrase: str, suggestions: list[str]) -> bool:
    """Whether one of the App Store's suggestions completes ``phrase``: its
    words in order, the last one as typed so far ("you" is completed by
    "youtube", "couponbird" by "couponbirds"), accents, apostrophe forms and
    a plural s aside ("options chain" by "option chain"). A phrase without
    words counts as completed."""
    words = [_singular(w) for w in _words(phrase)]
    if not words:
        return True
    head, last = words[:-1], words[-1]
    for suggestion in suggestions:
        candidate = [_singular(w) for w in _words(suggestion)]
        for start in range(len(candidate) - len(words) + 1):
            if candidate[start:start + len(head)] == head and candidate[start + len(head)].startswith(last):
                return True
    return False


def fetch_suggestions(phrase: str, storefront_id: int) -> list[str] | None:
    """The App Store's suggestions for ``phrase`` in one storefront, or None
    when the call fails. An empty list is also what an unknown storefront id
    answers, so a caller checks the storefront before reading an empty list
    as no completion."""
    try:
        response = requests.get(
            SUGGESTIONS_URL,
            params={"clientApplication": "Software", "term": phrase},
            headers={"X-Apple-Store-Front": f"{storefront_id}-1,29"},
            timeout=SUGGESTIONS_TIMEOUT,
        )
        if response.status_code != 200:
            return None
        return [hint["term"] for hint in plistlib.loads(response.content).get("hints", []) if hint.get("term")]
    except (requests.RequestException, plistlib.InvalidFileException, ValueError, KeyError, TypeError):
        return None


_health: dict[tuple[str, date], bool] = {}
_health_lock = threading.Lock()


def _answers(country: str, storefront: int) -> bool:
    """Whether the storefront completes HEALTH_PREFIX today, asked once a
    day per storefront and process. A failed call is not remembered."""
    key = (country, datetime.now(UTC).date())
    with _health_lock:
        if key in _health:
            return _health[key]
    hints = fetch_suggestions(HEALTH_PREFIX, storefront)
    if hints is None:
        return False
    with _health_lock:
        _health[key] = bool(hints)
    return bool(hints)


# At most this many words of a phrase are looked up one by one, so a long
# phrase never keeps a search (or the website's checker) waiting.
MAX_WORDS_ASKED = 6


def known_word(word: str, suggestions: list[str]) -> bool:
    """Whether ``word`` appears as a whole word (a plural s and accents aside)
    in one of the App Store's suggestions for it: "parlay" in "parlay
    builder", not "lumi" in "lumiviewer"."""
    target = _singular(word)
    return any(target in {_singular(w) for w in _words(s)} for s in suggestions)


_known: dict[tuple[str, int, date], bool] = {}
_known_lock = threading.Lock()


def _word_known(word: str, storefront: int) -> bool | None:
    """known_word for one word in one storefront, asked once a day per
    process; None when the call failed (not remembered)."""
    key = (word, storefront, datetime.now(UTC).date())
    with _known_lock:
        if key in _known:
            return _known[key]
    hints = fetch_suggestions(word, storefront)
    if hints is None:
        return None
    answer = known_word(word, hints)
    with _known_lock:
        if len(_known) > 20000:
            _known.clear()
        _known[key] = answer
    return answer


def completion(phrase: str, country: str) -> bool | None:
    """Whether ``phrase`` reads as a real search in the storefront
    ``country``: True when the App Store's suggestions complete it, or, for a
    phrase of several words they do not complete (real but rare, such as
    "football parlay"), when each of its words appears whole in its own
    suggestions. False marks gibberish ("dkjhdfkdf") and phrases with an
    invented word ("kupos melt"), which get the lowest popularity
    (services.POPULARITY_FLOOR). None when that cannot be told (a storefront
    without a verified id, a failed call, a storefront that completes nothing
    today, tests)."""
    from . import countries

    if os.environ.get("RESPECTASO_NO_SUGGESTIONS"):
        return None
    entry = countries.get(country or "")
    storefront = entry.storefront if entry else 0
    if not storefront or not _words(phrase):
        return None
    hints = fetch_suggestions(phrase, storefront)
    if hints is None:
        return None
    if offers_completion(phrase, hints):
        return True
    if not hints and not _answers(entry.code, storefront):
        return None
    words = list(dict.fromkeys(_words(phrase)))
    if len(words) < 2:
        return False
    for word in words[:MAX_WORDS_ASKED]:
        known = _word_known(word, storefront)
        if known is not True:
            return known
    return True
