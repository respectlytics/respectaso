"""The way back from a page the reader reached from somewhere else
(docs/development/BACK_LINK_PLAN.md).

The owner, 2026-10-02: on a page that explains details (the Apple Ads setup
guide, Settings, How the scores work) there was no way back to the screen
before it, and the Mac app has no browser Back button. Such a page now opens
with "Back to <the page you came from>" at the top left of its column.

Where it leads: the page the reader came from, when that is a page of this
app; moving between the tabs of one place (Settings) does not count, so Back
from any Settings tab returns to where the reader was before Settings. With
nothing to go on (a page opened directly), the page's natural parent. The
origin is kept per place in the session, so it survives a reload and a tab
switch.

The top level (Apps, Keywords, the Discover and Store tabs, Rivals) is reached from
the top bar and has no way back, except when a button on another page jumped
there, such as Simulate this metadata (the owner, 2026-10-02): such a link
carries ``back``, the page it was clicked on (static/js/back-link.js adds it
to every link in a page's content that opens another page), and the page it
opens then leads back there. A detail page reads ``back`` before the Referer.

Free-tier module: names aso_pro routes only as strings resolved when present.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

# What each page of the app is called in "Back to ...".
PAGE_NAMES = {
    "dashboard": "Keywords",
    "apps": "Apps",
    "ai_researcher": "AI Researcher", "pro_promo_researcher": "AI Researcher",
    "ai_competitor": "AI Competitor", "pro_promo_competitor": "AI Competitor",
    "top_terms": "Top Terms", "pro_promo_top_terms": "Top Terms",
    "opportunity": "Countries",
    "simulator": "Simulator", "pro_promo_simulator": "Simulator",
    "rival_tracker": "Rival Tracker", "pro_promo_rival_tracker": "Rival Tracker", "play_rivals": "Rival Tracker",
    "play_market": "Discover", "pro_promo_google_play": "Discover",
    "keywords_google_play": "Keywords", "pro_promo_play_searches": "Keywords",
    "store_page": "Store page", "store_health": "App health",
    "rival_setup": "Rival Tracker setup",
    "settings_ai": "AI settings",
    "settings_popularity": "Apple Ads settings",
    "settings_asc": "App Store Connect settings",
    "settings_play": "Google Play settings", "pro_promo_play_settings": "Google Play settings",
    "store_autopilot": "Get found", "store_pages": "Custom product pages", "store_results": "Sales & growth",
    "store_reviews": "Reviews",
    "store_how": "How Get found works", "store_pages_how": "How custom product pages work",
    "pro_promo_store": "Store",
    "settings_license": "License",
    "settings_mcp": "MCP settings",
    "settings_mac_app": "Mac App settings",
    "apple_ads_setup": "the Apple Ads setup guide",
    "methodology": "How the scores work",
    "whats_new": "What's new",
    "setup": "Install and update", "settings_setup": "Install and update",
    "routine": "Your routine",
}

# The pages with a way back: url name -> (the place it belongs to, its parent).
# Pages of one place share the place, so moving between them is not "coming
# from" anywhere.
BACK = {
    "settings_ai": ("settings", "aso:apps"),
    "settings_popularity": ("settings", "aso:apps"),
    "settings_asc": ("settings", "aso:apps"),
    "settings_play": ("settings", "aso:apps"),
    "pro_promo_play_settings": ("settings", "aso:apps"),
    "settings_license": ("settings", "aso:apps"),
    "settings_mcp": ("settings", "aso:apps"),
    "settings_mac_app": ("settings", "aso:apps"),
    "apple_ads_setup": ("apple_ads_setup", "aso:settings_popularity"),
    "methodology": ("methodology", "aso:apps"),
    "whats_new": ("whats_new", "aso:apps"),
    "setup": ("setup", "aso:apps"),
    "settings_setup": ("setup", "aso:apps"),
    "rival_setup": ("rival_setup", "aso_pro:rival_tracker"),
    "store_how": ("store_how", "aso_pro:store_autopilot"),
    "store_pages_how": ("store_pages_how", "aso_pro:store_pages"),
    "routine": ("routine", "aso:apps"),
}

# The top level: a way back only when a link jumped here (``back``).
TOP_LEVEL = {
    "apps", "dashboard", "opportunity", "ai_researcher", "ai_competitor", "top_terms", "simulator", "rival_tracker",
    "pro_promo_researcher", "pro_promo_competitor", "pro_promo_top_terms", "pro_promo_simulator",
    "pro_promo_rival_tracker", "store_autopilot", "store_pages", "store_results", "store_reviews",
    "pro_promo_store", "play_rivals", "play_market", "pro_promo_google_play", "keywords_google_play",
    "pro_promo_play_searches", "store_page", "store_health",
}

SESSION_PREFIX = "back_to:"


def _jumped_from(request):
    """(path with query, url name) of the page a link jumped here from, its
    ``back``, or None. Only a path of this app: never another site."""
    back = request.GET.get("back") or ""
    if not back.startswith("/") or back.startswith("//") or "\\" in back:
        return None
    return _page_at(urlsplit(back))


def _page_at(parts):
    from django.urls import Resolver404, resolve

    try:
        name = resolve(parts.path).url_name
    except Resolver404:
        return None
    if name not in PAGE_NAMES:
        return None
    return parts.path + (f"?{parts.query}" if parts.query else ""), name


def _referring_page(request):
    """(path with query, url name) of the app page the reader came from, or
    None for no referrer, another site, or an address that is no page."""
    referrer = request.headers.get("Referer") or ""
    if not referrer:
        return None
    parts = urlsplit(referrer)
    if parts.netloc and parts.netloc != request.get_host():
        return None
    return _page_at(parts)


def _returned_to(request) -> bool:
    """The reader came back here from a page they opened from here: the page before carried
    ``back`` pointing at this one (its "Back to ..." link, or the browser's own back). Such an
    arrival is a return, never a new origin: Settings, Google Play, a sample opened from it and
    Back led to "Back to Keywords" on Settings (owner, 2026-12-19)."""
    referrer = request.headers.get("Referer") or ""
    parts = urlsplit(referrer)
    if not referrer or (parts.netloc and parts.netloc != request.get_host()):
        return False
    back = (parse_qs(parts.query).get("back") or [""])[0]
    return back.startswith("/") and urlsplit(back).path == request.path


def _origin(session, place: str, parent: str) -> dict:
    """Where a place leads back to: its stored origin, else its parent."""
    from django.urls import NoReverseMatch, reverse

    stored = session.get(SESSION_PREFIX + place) if session is not None else None
    if isinstance(stored, dict) and stored.get("url") and stored.get("label"):
        return {"url": stored["url"], "label": stored["label"]}
    try:
        return {"url": reverse(parent), "label": PAGE_NAMES[parent.split(":", 1)[1]]}
    except NoReverseMatch:   # the free edition has no Rival Tracker route
        return {"url": reverse("aso:apps"), "label": PAGE_NAMES["apps"]}


def back_link(request) -> dict | None:
    """{"url", "label"} for the page's "Back to ...", or None at the top level."""
    from .ui_memory import is_full_page_load

    match = getattr(request, "resolver_match", None)
    name = match.url_name if match is not None else ""
    if name in TOP_LEVEL:
        jumped = _jumped_from(request)
        if jumped is None or jumped[1] == name:
            return None
        # Coming from a page that leads back here (setup's "Open Rival Tracker") is a
        # return: the two would otherwise lead back to each other for ever (2026-12-16).
        if BACK.get(jumped[1], (None, ""))[1].split(":", 1)[-1] == name:
            return None
        return {"url": jumped[0], "label": PAGE_NAMES[jumped[1]]}
    if name not in BACK:
        return None
    place, parent = BACK[name]
    session = getattr(request, "session", None)
    key = SESSION_PREFIX + place

    came_from = _jumped_from(request) or _referring_page(request)
    if came_from is not None and not request.GET.get("back") and _returned_to(request):
        came_from = None
    if came_from is not None:
        path, ref_name = came_from
        ref_place = BACK.get(ref_name, (None, None))
        # Coming back from a page opened from here (the setup guide, opened
        # from Settings) is a return, not an origin: the way back stays where
        # it was, or Back would lead in a loop between the two (2026-10-02).
        returning = (ref_place[0] is not None and ref_place[0] != place
                     and urlsplit(_origin(session, *ref_place)["url"]).path == request.path)
        if ref_place[0] != place and not returning:
            origin = {"url": path, "label": PAGE_NAMES[ref_name]}
            if session is not None and is_full_page_load(request) and session.get(key) != origin:
                session[key] = origin
            return origin
    return _origin(session, place, parent)
