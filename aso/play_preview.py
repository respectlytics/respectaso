"""Sample-data previews of Google Play: the Store section's five Google Play tabs, Keywords'
Google Play searches and Rival Tracker's Google Play side.

Google Play runs in the RespectASO Mac app, with Pro; the free edition shows what each screen
does with invented sleep apps and sends people to the Mac app (Discover's "Is Google Play worth
it?" preview is aso/play_market_preview.py). The Mac app with Pro shows the same pictures before
Google Play is connected (``connect_url``: owner, 2026-12-18), unblurred, with Connect Google Play
as the one button. Free-tier module: no network, no database.
"""

from __future__ import annotations

from . import pro_preview_words

# Said once on every Google Play preview, under its headline.
MAC_APP = "Google Play runs in the RespectASO Mac app, with Pro."
BODY = f"A preview with sample data. {MAC_APP}"
# Said once on every Google Play sample in the Mac app before Google Play is connected.
CONNECT_BODY = "A sample with invented apps. Connect Google Play to see your own apps here."
CONNECT_LABEL = "Connect Google Play…"

STORE_TABS = {
    "found": {"label": "Get found", "title": "Get found in more searches on Google Play",
              "lead": "See what people search to find your app, and let AI write text for those searches.",
              "headline": "Get found on Google Play, from your own Play Console",
              "card": "Write your Google Play text for the searches that bring people",
              "badge": "Sample · searches locked"},
    "page": {"label": "Store page", "title": "Your Google Play store page",
             "lead": "Screenshots, the feature graphic and What's new, ready for Google Play before you send them.",
             "headline": "Change your Google Play store page without opening Play Console",
             "card": "Every image and What's new in one place, checked before it goes out", "badge": "Sample"},
    "results": {"label": "Sales & growth", "title": "Sales & growth on Google Play",
                "lead": "Installs, store visitors and earnings from your own Play Console.",
                "headline": "See your Google Play installs and earnings beside the App Store",
                "card": "Where your installs come from", "badge": "Sample"},
    "reviews": {"label": "Reviews", "title": "Reviews on Google Play",
                "lead": "Answer every review, by hand or drafted in the reviewer's language.",
                "headline": "Answer every Google Play review in the reviewer's language",
                "card": "A reply drafted in each reviewer's language", "badge": "Sample"},
    "health": {"label": "App health", "title": "App health on Google Play",
               "lead": "See how often people see your app crash or freeze, against Google's limits.",
               "headline": "Know before Google shows your app less",
               "card": "Crashes and freezes, against Google's limits", "badge": "Sample"},
}

SAMPLE_SEARCHES = (("sleep sounds", "4,210", "31%"), ("rain sounds for sleep", "2,380", "38%"),
                   ("white noise", "1,960", "22%"))
SAMPLE_TITLE = {"now": "Moonpond: Sleep Sounds", "proposed": "Moonpond: Sleep Sounds", "added": "& Rain"}
SAMPLE_SHOTS = ("Fall asleep to rain", "Mix your own sounds", "A timer that fades out", "Sleep sounds offline")
SAMPLE_GRAPHIC = "Sleep sounds that fade out gently"
SAMPLE_WHATS_NEW = (("English (United States)", "Rain now fades out gently when the timer ends."),)
SAMPLE_KPIS = (("Installs", "667", "+12%"), ("Store visitors", "4,120", "+6%"), ("Earnings", "USD 312", "+9%"))
SAMPLE_SOURCES = (("Google Play search", "58%", "387"), ("Google Play explore", "27%", "180"),
                  ("Other", "15%", "100"))
# One in English and one in German, each reply drafted in its reviewer's language (owner, 2026-12-18).
SAMPLE_REVIEWS = (
    {"stars": 2, "reviewer": "Emma", "country": "Canada", "language": "English",
     "body": "The timer stops too early, otherwise a lovely app.",
     "reply": "Thanks, Emma! From version 2.5 the timer runs to the end and lets the rain fade out gently."},
    {"stars": 3, "reviewer": "Lukas", "country": "Germany", "language": "German",
     "body": "Der Timer stoppt zu früh, sonst eine tolle App.",
     "reply": "Danke, Lukas! Ab Version 2.5 läuft der Timer bis zum Ende und lässt den Regen sanft ausklingen."},
)
SAMPLE_HEALTH = (("Crash rate", "0.62%", "1.09%", 40), ("Not responding rate", "0.21%", "0.47%", 31))
SAMPLE_MODELS = (("Galaxy A14", "9.1%", True), ("Redmi Note 12", "0.8%", False), ("Pixel 7", "0.4%", False))

# Keywords, Google Play: (search, visitors, change, installed, App Store rank)
SAMPLE_KEYWORD_SEARCHES = (("sleep sounds", "4,210", "+12%", "31%", "#8"),
                           ("rain sounds for sleep", "2,380", "+31%", "38%", ""),
                           ("white noise", "1,960", "-4%", "22%", "#14"),
                           ("brown noise", "870", "+48%", "27%", ""))

# Rival Tracker, Google Play: (app, rating, ratings, installs, latest change, own app)
SAMPLE_RIVAL_ROWS = (("Moonpond", "4.6", "1,284", "1M+", "", True),
                     ("Driftwell", "4.4", "8,930", "5M+", "Rewrote its short description", False),
                     ("Hushly", "4.7", "22,140", "10M+", "Reached 10M+ installs", False),
                     ("Nightfern", "4.2", "3,105", "1M+", "", False))
SAMPLE_RIVAL_CHANGES = (("write", "Driftwell rewrote its short description."),
                        ("up", "Hushly reached 10M+ installs."),
                        ("star", "Nightfern gained 140 ratings in one day, about 6 times its usual pace."))


def cta(headline: str) -> dict:
    """The free edition's call to action on a Google Play preview."""
    return {**pro_preview_words.cta("google_play", pro_preview_words.STATE_FREE), "headline": headline, "body": BODY}


def connect_cta(headline: str, url: str) -> dict:
    """The Mac app's call to action on a Google Play sample before Google Play is connected."""
    return {"headline": headline, "body": CONNECT_BODY, "primary_label": CONNECT_LABEL, "primary_url": url,
            "primary_external": False, "primary_tone": "sky", "secondary_label": "", "secondary_url": "",
            "video_url": "", "table_line": ""}


def store_choices(selected: str, app_store_url: str, google_play_url: str) -> list[dict]:
    """The App Store and Google Play switch on a free preview."""
    return [{"key": "app_store", "label": "App Store", "url": app_store_url, "selected": selected == "app_store"},
            {"key": "google_play", "label": "Google Play", "url": google_play_url,
             "selected": selected == "google_play"}]


def store_context(tab: str, *, connect_url: str | None = None, store_tabs: list | None = None,
                  choices: list | None = None) -> dict:
    """Context for aso/play_store_preview.html: one Google Play tab of the Store section. With
    ``connect_url`` (the Mac app before Google Play is connected), the Mac app's own ``store_tabs``
    and ``choices`` and nothing locked."""
    from django.urls import reverse

    if tab not in STORE_TABS:
        tab = "found"
    words = STORE_TABS[tab]
    locked = connect_url is None
    if not locked:
        return {"preview": {
            **_store_pictures(), "tab": tab, "words": {**words, "badge": "Sample"}, "locked": False,
            "cta": connect_cta(words["headline"], connect_url), "store_tabs": store_tabs or [],
            "choices": choices or []}}
    base = reverse("aso:pro_promo_store")
    return {"preview": {
        **_store_pictures(), "tab": tab, "words": words, "cta": cta(words["headline"]), "locked": True,
        # A tab of one store has no switch, as in the Pro edition; a switch keeps the tab.
        "choices": (store_choices("google_play", base if tab == "found" else f"{base}?tab={tab}",
                                  f"{base}?store=google_play&tab={tab}")
                    if tab in ("found", "results", "reviews") else []),
    }}


def _store_pictures() -> dict:
    """The sample data every Google Play Store tab draws."""
    return {
        "searches": SAMPLE_SEARCHES, "title": SAMPLE_TITLE, "shots": SAMPLE_SHOTS, "graphic": SAMPLE_GRAPHIC,
        "whats_new": SAMPLE_WHATS_NEW, "kpis": SAMPLE_KPIS, "sources": SAMPLE_SOURCES,
        "reviews": [{**r, "full": range(r["stars"]), "empty": range(5 - r["stars"])} for r in SAMPLE_REVIEWS],
        "health": [{"title": t, "rate": r, "limit": lim, "at": at} for t, r, lim, at in SAMPLE_HEALTH],
        "models": [{"label": m, "rate": r, "over": o} for m, r, o in SAMPLE_MODELS],
    }


def keywords_context(*, connect_url: str | None = None, choices: list | None = None) -> dict:
    """Context for aso/play_keywords_preview.html: Keywords' Google Play searches. With
    ``connect_url``, the Mac app before Google Play is connected, with its own ``choices``."""
    from django.urls import reverse

    headline = "See the searches that bring people to your Google Play page"
    return {"preview": {
        "locked": connect_url is None,
        "cta": cta(headline) if connect_url is None else connect_cta(headline, connect_url),
        "choices": (store_choices("google_play", reverse("aso:dashboard"), reverse("aso:pro_promo_play_searches"))
                    if connect_url is None else choices or []),
        "rows": [{"term": t, "visitors": v, "change": c, "up": c.startswith("+"), "installed": i, "rank": r}
                 for t, v, c, i, r in SAMPLE_KEYWORD_SEARCHES],
    }}


def settings_context() -> dict:
    """Context for aso/settings_play_preview.html: Settings → Google Play."""
    return {"preview": {"cta": {**cta("Connect your Google Play apps"), "body": MAC_APP}}}


def rivals_context(*, connect_url: str | None = None, choices: list | None = None) -> dict:
    """Context for aso/play_rivals_preview.html: Rival Tracker's Google Play side. With
    ``connect_url``, the Mac app before Google Play is connected, with its own ``choices``."""
    from django.urls import reverse

    base = reverse("aso:pro_promo_rival_tracker")
    headline = "Follow your rivals on Google Play, every day"
    return {"preview": {
        "locked": connect_url is None,
        "cta": cta(headline) if connect_url is None else connect_cta(headline, connect_url),
        "choices": (store_choices("google_play", base, f"{base}?store=google_play")
                    if connect_url is None else choices or []),
        "rows": [{"name": n, "rating": r, "ratings": c, "installs": i, "latest": latest, "own": own}
                 for n, r, c, i, latest, own in SAMPLE_RIVAL_ROWS],
        "changes": [{"icon": icon, "text": text} for icon, text in SAMPLE_RIVAL_CHANGES],
        "suggestions": (("Slumbra", "1M+"), ("Tidebreath", "500K+"), ("Quietpine", "100K+")),
    }}
