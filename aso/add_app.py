"""Adding an app: the one Add an app dialog every page opens
(aso/partials/add_app_dialog.html, static/js/add-app.js) and the writers
behind it.

The dialog finds any app in the App Store by name or link, or takes one by
hand (name and an optional bundle ID), in both editions. The Pro build adds
the apps of each connected store account through ``account_sources``:
callables that answer ``{"key", "title", "apps": [{"id", "name", "detail",
"on_store", "joins"}], "url": <the endpoint that adds them>}`` or None. An
app not on the public store (``on_store`` false) is listed apart and only
ever added by its own tick; ``joins`` are tracked apps it may be added to.
The free edition registers none, so its dialog is search and manual only.

Adding is idempotent: an app already tracked (by its App Store ID, or by
hand with the same name and bundle ID) is found, never added twice, so a
second click or a second request changes nothing.
"""

from __future__ import annotations

from django.db import IntegrityError, transaction

from .models import App

account_sources: list = []
# The Pro build's Google Play line when its account's apps are not listed: a callable answering
# {"line", "label", "url"} (a link only to connect: buying Pro is the top bar's button) or None.
play_hint_sources: list = []


def play_hint() -> dict | None:
    """The dialog's one line about Google Play apps where none are listed: how to get them there
    (owner, 2026-12-18: "what if i wanna add a play store app first?"). The free edition sends
    people to the Mac app; the Pro build asks its own sources."""
    if not account_sources:      # the top bar's one Pro button is the way there: no second one here
        return {"line": "Google Play apps are added in the RespectASO Mac app, with Pro.", "label": "", "url": ""}
    for source in play_hint_sources:
        if (hint := source()):
            return hint
    return None


def account_sections() -> list[dict]:
    """The account apps the dialog offers, one section per source that has
    any, each counting the apps on the store and those not; [] without a
    source (the free edition) or with nothing to add."""
    found = []
    for source in account_sources:
        section = source()
        if section and section.get("apps"):
            on_store = sum(1 for a in section["apps"] if a.get("on_store"))
            found.append({**section, "on_store_count": on_store, "hidden_count": len(section["apps"]) - on_store})
    return found


def add_from_store(track_id: int, *, name: str = "", bundle_id: str = "", store_url: str = "",
                   icon_url: str = "", seller_name: str = "", join: App | None = None) -> tuple[App, bool]:
    """Track the App Store app ``track_id``: (the app, whether it was new).
    An app already tracked is answered as it is. With ``join``, a tracked app
    with no App Store listing yet, the listing becomes that app's."""
    defaults = {"name": (name or "App")[:200], "bundle_id": (bundle_id or "")[:200],
                "store_url": store_url or "", "icon_url": icon_url or "",
                "seller_name": (seller_name or "")[:200]}
    if join is not None and join.track_id is None and not App.objects.filter(track_id=int(track_id)).exists():
        listing = {k: v for k, v in defaults.items() if k not in ("name", "bundle_id")}
        App.objects.filter(pk=join.pk, track_id__isnull=True).update(track_id=int(track_id), **listing)
        join.refresh_from_db()
        if join.track_id == int(track_id):
            return join, True
    try:
        with transaction.atomic():
            return App.objects.get_or_create(track_id=int(track_id), defaults=defaults)
    except IntegrityError:          # the same app added by a second request at the same moment
        return App.objects.get(track_id=int(track_id)), False


def add_manual(name: str, bundle_id: str = "") -> tuple[App, bool]:
    """Track an app by hand (no App Store listing): (the app, whether it was
    new). The same name and bundle ID added again is the app already there."""
    name, bundle_id = (name or "").strip()[:200], (bundle_id or "").strip()[:200]
    same = App.objects.filter(track_id__isnull=True, name__iexact=name, bundle_id__iexact=bundle_id).first()
    if same is not None:
        return same, False
    return App.objects.create(name=name, bundle_id=bundle_id), True


def names_sentence(names: list[str]) -> str:
    """'Lullgate', 'Lullgate and Moonpond', 'Lullgate, Moonpond and Tidewell'."""
    names = [n for n in names if n]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def result_message(added: list[str], already: list[str]) -> str:
    """What the dialog says after an add."""
    parts = []
    if added:
        parts.append(f"Added {names_sentence(added)}.")
    if already:
        verb = "was" if len(already) == 1 else "were"
        parts.append(f"{names_sentence(already)} {verb} already in your apps.")
    return " ".join(parts) or "Nothing to add."


# How many of an app's storefronts a refresh asks in turn while Apple has
# no listing there: a person waits on the answer.
REFRESH_STOREFRONTS = 3


def refresh_listing(app: App) -> tuple[str, list[str]]:
    """Read an app's name, icon and seller again from the App Store and keep
    them: (status, storefronts asked). Status is "renamed", "current",
    "missing" (Apple has no listing in the storefronts asked), "unanswered"
    (Apple did not answer) or "manual" (an app added by hand has no listing).

    It looks in the storefronts the app is known in (app_profiles.
    known_storefronts: its link's, then those its profile was read in), up
    to REFRESH_STOREFRONTS of them in turn while Apple has no listing. The
    Apps page's Refresh and the MCP tool refresh_app come here."""
    from . import app_profiles
    from .services import ITunesAPIError, ITunesSearchService

    if not app.track_id:
        return "manual", []
    itunes = ITunesSearchService()
    asked, fresh = [], None
    for country in app_profiles.known_storefronts(app)[:REFRESH_STOREFRONTS]:
        asked.append(country)
        # A person waits on the answer: one call each, no retries (lookup_by_id).
        try:
            fresh = itunes.lookup_by_id(app.track_id, country=country, retry=False)
        except ITunesAPIError:
            return "unanswered", asked
        if fresh:
            break
    if not fresh:
        return "missing", asked
    old_name = app.name
    app.name = fresh.get("trackName") or app.name
    app.icon_url = fresh.get("artworkUrl100") or app.icon_url
    app.seller_name = fresh.get("sellerName") or app.seller_name
    app.save(update_fields=["name", "icon_url", "seller_name"])
    return ("renamed" if app.name != old_name else "current"), asked
