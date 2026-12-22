"""What is left before a screen's main action can start (owner, 2026-12-22).

Every screen whose main button waits for the person (languages to choose, the
brand in app names, an app to pick, an AI provider) lists what is left in one
thin card right above that button: "Before you draft: 1 choice left", each
item a check once done (with Change) or an empty ring with the button that
does it. One look everywhere, drawn only by aso/partials/left_to_do.html and
kept in step by static/js/left-to-do.js, which also keeps the main button off
while anything is left and hides the card once nothing is.

Guarded by aso/tests/test_left_to_do.py. Free tier: no aso_pro import.
"""

from __future__ import annotations


def item(key: str, label: str, *, done: bool = False, done_label: str = "", hint: str = "",
         button: str = "", change: str = "Change…", dialog: str = "", click: str = "", focus: str = "",
         href: str = "", field: str = "") -> dict:
    """One thing to do. Its button opens a dialog (``dialog``: its id), clicks another control
    (``click``: a CSS selector), puts the cursor in a field (``focus``: a selector) or opens a
    page (``href``); ``change`` is the same action's words once the item is done. With ``field``
    (a selector) the item is done while that field holds something, checked as it changes."""
    return {"key": key, "label": label, "done": bool(done), "done_label": done_label or label,
            "hint": hint, "button": button, "change": change, "dialog": dialog, "click": click,
            "focus": focus, "href": href, "field": field}


def plural(noun: str, count: int) -> str:
    if count == 1:
        return noun
    return noun[:-1] + "ies" if noun.endswith("y") and noun[-2:-1] not in "aeiou" else noun + "s"


def checklist(list_id: str, action: str, items: list[dict], *, noun: str = "step", gate: str = "") -> dict:
    """The card's context: ``action`` completes "Before you ___", ``noun`` counts what is left
    ("1 choice left"), and ``gate`` is a selector of the buttons that wait for it."""
    left = sum(1 for i in items if not i["done"])
    first = next((i["key"] for i in items if not i["done"]), "")
    items = [{**i, "first": i["key"] == first} for i in items]
    return {"id": list_id, "action": action, "noun": noun, "items": items, "left": left,
            "title": title(action, left, noun), "gate": gate}


def title(action: str, left: int, noun: str = "step") -> str:
    return f"Before you {action}: {left} {plural(noun, left)} left"
