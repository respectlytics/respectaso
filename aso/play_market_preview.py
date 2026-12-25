"""Sample-data preview of Discover's Google Play tab ("Is Google Play worth it?").

Shown in the free edition and in a Pro build without a valid licence: the page as Pro draws
it, with invented sleep apps for rivals, so people see what the tab tells them before they
have Pro. Free-tier module: no network, no database.
"""

from __future__ import annotations

from . import play_worth, pro_preview_words

STATE_FREE = "free"
STATE_UNLICENSED = "unlicensed"
STATE_EXPIRED = "expired"
STATES = (STATE_FREE, STATE_UNLICENSED, STATE_EXPIRED)

# (rival, App Store ratings, App Store average, on Google Play, installs, rating, ratings)
SAMPLE_RIVALS = (
    ("Hushly", 9840, 4.7, True, "10M+", 4.6, 21904),
    ("Driftwell", 4210, 4.5, True, "1M+", 4.4, 9312),
    ("Nightfern", 2380, 4.6, True, "500K+", 4.5, 4120),
    ("Slumbra", 1150, 4.3, False, "", None, None),
    ("Tidebreath", 760, 4.4, True, "100K+", 4.2, 1249),
)
INSTALLS_FLOOR = {"10M+": 10_000_000, "1M+": 1_000_000, "500K+": 500_000, "100K+": 100_000}
SAMPLE_OWN = {"name": "Your app", "icon_url": "", "track_id": 0, "package": "", "how": "", "on_play": False,
              "url": "", "looking": False, "unread": False, "as_ratings": 3180, "as_rating": 4.6,
              "gp_ratings": None, "rating": None, "installs": ""}


def sample_rows() -> list[dict]:
    return [{"name": name, "checked": True, "found": found, "installs": installs, "rating": rating, "ratings": ratings,
             "gp_ratings": ratings, "as_ratings": as_ratings, "as_rating": as_rating,
             "installs_min": INSTALLS_FLOOR.get(installs)}
            for name, as_ratings, as_rating, found, installs, rating, ratings in SAMPLE_RIVALS]


def preview_context(state: str, *, license_url: str | None = None) -> dict:
    """Template context for aso/play_market_preview.html. ``license_url`` is the Pro build's
    Settings, License page, passed in by the Pro view."""
    if state not in STATES:
        raise ValueError(f"unknown preview state: {state!r}")
    cta = pro_preview_words.cta("google_play", state, license_url)
    if state == STATE_FREE:
        from .play_preview import BODY

        cta = {**cta, "body": BODY}
    rows = sample_rows()
    found = [r for r in rows if r["found"]]
    return {"preview": {
        "state": state, "cta": cta, "rows": rows, "found": len(found), "total": len(rows),
        "largest": found[0], "ratings": sum(r["ratings"] for r in found), "own": SAMPLE_OWN, "collecting": None, "read_on": None,
        "verdict": play_worth.verdict(short="your app", own=SAMPLE_OWN, rows=rows, checked=True),
    }}
