"""One developer's name in two spellings ("Hushly Labs" and "Hushly Labs, Inc."), on either store."""

from __future__ import annotations

from aso.words import tokenize_words

_COMPANY = frozenset({"inc", "llc", "ltd", "limited", "gmbh", "ab", "co", "corp", "corporation", "sa", "bv", "oy", "pty"})


def developer_key(name: str) -> str:
    """A developer's name without punctuation, spaces or a company form, to compare two."""
    words = tokenize_words(name or "")
    if words[-2:] == ["s", "a"]:       # "S.A." splits in two
        words = words[:-2]
    return "".join(w for w in words if w not in _COMPANY)
