"""The free edition's Google Play previews (aso/play_preview.py): every placeholder shows sample
data, sends people to the Mac app, and is built from a module that reaches no network."""

import ast
from pathlib import Path
from unittest import mock

from django.test import RequestFactory, TestCase
from django.urls import resolve, reverse
from django.utils.html import escape

from aso import play_preview, views
from aso.templatetags.aso_tags import free_store_choices

BODY = "Google Play runs in the RespectASO Mac app, with Pro."
MODULE = Path(play_preview.__file__)


def _get(url: str) -> str:
    """The free view for a free address: in the Pro build the same path is the Pro page."""
    path = url.split("?")[0]
    view = {reverse("aso:pro_promo_store"): views.pro_promo_store_view,
            reverse("aso:pro_promo_play_searches"): views.pro_promo_play_searches_view,
            reverse("aso:pro_promo_rival_tracker"): views.pro_promo_rival_tracker_view,
            reverse("aso:pro_promo_google_play"): views.pro_promo_google_play_view,
            reverse("aso:pro_promo_play_settings"): views.pro_promo_play_settings_view}[path]
    return view(RequestFactory().get(url)).content.decode()


def _pages():
    store = reverse("aso:pro_promo_store")
    yield from (f"{store}?store=google_play&tab={tab}" for tab in play_preview.STORE_TABS)
    yield reverse("aso:pro_promo_play_searches")
    yield reverse("aso:pro_promo_rival_tracker") + "?store=google_play"
    yield reverse("aso:pro_promo_play_settings")
    yield reverse("aso:pro_promo_google_play")


class PlaceholderTest(TestCase):
    def test_every_placeholder_names_the_mac_app_and_offers_it(self):
        for url in _pages():
            with self.subTest(url=url):
                page = _get(url)
                self.assertIn(BODY, page)
                self.assertIn("Get Pro for Mac", page)

    def test_the_five_store_tabs_and_their_locked_actions(self):
        store = reverse("aso:pro_promo_store")
        for tab, locked in (("found", "Send to Google Play"), ("page", "Save in Play Console"),
                            ("reviews", "Post reply"), ("results", None), ("health", None)):
            with self.subTest(tab=tab):
                page = _get(f"{store}?store=google_play&tab={tab}")
                self.assertIn(f'data-store-tab="{tab}"', page)
                for words in play_preview.STORE_TABS.values():
                    self.assertIn(escape(words["label"]), page)
                if locked:
                    self.assertIn(locked, page)
                    self.assertIn("pro-lock", page)
        page = _get(f"{store}?store=google_play&tab=nothing")
        self.assertIn('data-store-tab="found"', page)

    def test_searches_are_locked_where_they_are_the_value(self):
        store = reverse("aso:pro_promo_store")
        for url in (f"{store}?store=google_play", reverse("aso:pro_promo_play_searches")):
            page = _get(url)
            self.assertIn("Sample · searches locked", page)
            self.assertIn('<span class="preview-term blur-sm">sleep sounds</span>', page)

    def test_the_store_switch_leads_both_ways(self):
        store = reverse("aso:pro_promo_store")
        app_store = _get(store)
        self.assertIn(f'href="{store}?store=google_play&amp;tab=found"', app_store)
        google_play = _get(f"{store}?store=google_play")
        self.assertIn(f'href="{store}"', google_play)
        self.assertIn('data-store-choice="google_play" aria-current="true"', google_play)
        # A switch keeps the tab, and a tab of one store has none, as in the Pro edition.
        self.assertIn(f'href="{store}?store=google_play&amp;tab=reviews"', _get(f"{store}?tab=reviews"))
        self.assertIn(f'href="{store}?tab=results"', _get(f"{store}?store=google_play&tab=results"))
        for one_store in (f"{store}?tab=pages", f"{store}?store=google_play&tab=page",
                          f"{store}?store=google_play&tab=health"):
            self.assertNotIn("data-store-choice", _get(one_store), one_store)

    def test_keywords_and_rival_tracker_switch_to_their_google_play_preview(self):
        keywords = {c["key"]: c for c in free_store_choices("keywords")}
        self.assertEqual(keywords["google_play"]["url"], reverse("aso:pro_promo_play_searches"))
        self.assertEqual(keywords["app_store"]["url"], reverse("aso:dashboard"))
        self.assertTrue(keywords["app_store"]["selected"])
        rivals = {c["key"]: c for c in free_store_choices("rivals")}
        self.assertEqual(rivals["google_play"]["url"], reverse("aso:pro_promo_rival_tracker") + "?store=google_play")


class ModuleTest(TestCase):
    def test_the_previews_reach_no_network_and_no_database(self):
        tree = ast.parse(MODULE.read_text())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(("." * node.level) + (node.module or ""))
        self.assertEqual(imported, {"__future__", ".", "django.urls"})


class SettingsPaneTest(TestCase):
    def test_the_free_settings_pane_says_what_connecting_gives(self):
        page = _get(reverse("aso:pro_promo_play_settings"))
        for words in ("What connecting gives you", "Your store page, drafted", "Your numbers, side by side",
                      "Every review, answered", "Get Pro for Mac", play_preview.MAC_APP):
            self.assertIn(words, page)
        self.assertNotIn("sample data", page)

    def test_the_free_build_lists_it_among_the_settings_tabs(self):
        from aso import context_processors

        request = RequestFactory().get(reverse("aso:pro_promo_play_settings"))
        request.resolver_match = resolve(request.path)
        from django.apps import apps

        installed = apps.is_installed
        with mock.patch.object(apps, "is_installed", lambda name: name != "aso_pro" and installed(name)):
            tabs = context_processors.nav(request)["settings_tabs"]
        play = [t for t in tabs if t["key"] == "settings_play"]
        self.assertEqual(len(play), 1)
        self.assertEqual(play[0]["url"], reverse("aso:pro_promo_play_settings"))
        self.assertTrue(play[0]["active"])
