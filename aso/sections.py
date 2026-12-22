"""Where the top bar's Keywords, Store and Rivals lead: the page of that section shown last,
for the app picked last, worked out when the section is clicked (owner, 2026-12-16: leaving
Reviews on Both stores and coming back opened Get found; Rivals forgot its Google Play side).

The bar and the Mac app's toolbar link to ``aso:section`` (aso/views.py section_view), which
redirects here. Worked out at the click, never when the page was drawn: an app picked on a page
without a reload would otherwise leave the bar pointing at the app before it.
"""

from __future__ import annotations

from . import ui_memory

# The pages of each section the bar can reopen, the first its default. A page of a section is
# remembered as it is shown (aso/context_processors.py nav).
PAGES = {
    "keywords": ("dashboard", "keywords_google_play"),
    "store": ("store_autopilot", "simulator", "store_pages", "store_page", "store_results",
              "store_reviews", "store_health"),
    "rivals": ("rival_tracker", "play_rivals"),
}
MEMORY = {"keywords": ui_memory.KEYWORDS_PAGE, "store": ui_memory.STORE_TAB, "rivals": ui_memory.RIVALS_PAGE}
NAMESPACE = {"dashboard": "aso"}
FREE = {"keywords": "aso:dashboard", "store": "aso:pro_promo_store", "rivals": "aso:pro_promo_rival_tracker"}


def remember(request, name: str) -> None:
    """Remember ``name`` as its section's page shown last, on a full page load."""
    session = getattr(request, "session", None)
    if session is None or not ui_memory.is_full_page_load(request):
        return
    for section, pages in PAGES.items():
        # A section's first page is what it opens anyway, so showing it writes nothing until
        # another page was shown: a visitor who chose nothing gets no session.
        if name in pages and session.get(MEMORY[section], pages[0]) != name:
            session[MEMORY[section]] = name


def target(request, section: str) -> str:
    """The address the bar's ``section`` opens now."""
    from django.apps import apps
    from django.urls import reverse

    if not apps.is_installed("aso_pro"):    # the free edition: Keywords, and the Pro previews
        return reverse(FREE[section])
    pages = PAGES[section]
    session = getattr(request, "session", None)
    page = session.get(MEMORY[section]) if session is not None else None
    if page not in pages:
        page = pages[0]
    try:
        page = _fits(page, section, _current_app(request))
    except Exception:  # noqa: BLE001 (the bar always leads somewhere: the section's first page)
        page = pages[0]
    return reverse(f"{NAMESPACE.get(page, 'aso_pro')}:{page}")


def _current_app(request):
    from .models import App

    app_id = ui_memory.current_app_id(request)
    return App.objects.filter(pk=app_id).first() if app_id else None


def _fits(page: str, section: str, app) -> str:
    """``page``, or its section's page for ``app`` when ``app`` is not on its store."""
    if app is None:
        return page
    if section == "store":
        from aso_pro.store import stores

        return page if stores.fits(app, page) else PAGES["store"][0]
    from aso_pro.models import PlayApp

    on_play = PlayApp.objects.filter(app=app).exists()
    if section == "rivals":
        if page == "play_rivals" and not on_play:
            return "rival_tracker"
        if page == "rival_tracker" and on_play and not app.track_id:
            return "play_rivals"
    if section == "keywords" and page == "keywords_google_play" and not on_play:
        return "dashboard"
    return page
