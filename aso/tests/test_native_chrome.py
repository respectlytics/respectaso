"""The Mac app's native toolbar, menu bar and Settings window as the pages
see them (aso/desktop_bridge.py chrome, base.html, static/js/native-chrome.js).

With the toolbar on screen a page leaves out its web top bar and hands the
Mac app its sections, title, Pro button, help links and To do count; without
it (Docker, a browser, a toolbar that failed) the page keeps its own bar, so
navigation is never lost. Settings pages belong in the Settings window, which
holds their panes in its own toolbar, so they draw no tabs or way back there.
"""

import json
import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from aso import desktop_bridge
from aso.copy_rules import dash_punctuation_in


class ToolbarBackend:
    def __init__(self, on_screen=True):
        self.on_screen = on_screen

    def has_native_chrome(self):
        return self.on_screen


class FailingBackend:
    def has_native_chrome(self):
        raise RuntimeError("AppKit said no")


def chrome_of(html: str) -> dict:
    found = re.search(r'<script id="native-chrome-data" type="application/json">(.*?)</script>', html, re.DOTALL)
    return json.loads(found.group(1)) if found else {}


class NativeChromeTest(TestCase):
    def setUp(self):
        desktop_bridge.unregister_backend()
        self.addCleanup(desktop_bridge.unregister_backend)

    def page(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_without_the_toolbar_the_page_keeps_its_own_bar(self):
        for backend in (None, ToolbarBackend(on_screen=False), FailingBackend()):
            desktop_bridge.unregister_backend()
            if backend is not None:
                desktop_bridge.register_backend(backend)
            if isinstance(backend, FailingBackend):    # the failure is logged, and the page still opens
                with self.assertLogs("aso.desktop_bridge", level="ERROR"):
                    html = self.page(reverse("aso:apps"))
            else:
                html = self.page(reverse("aso:apps"))
            self.assertIn("data-top-sections", html)
            self.assertNotIn("native-chrome-data", html)
            self.assertNotIn("native-chrome.js", html)

    def test_with_the_toolbar_the_page_hands_it_the_bar(self):
        desktop_bridge.register_backend(ToolbarBackend())
        html = self.page(reverse("aso:apps"))
        self.assertNotIn("data-top-sections", html)
        self.assertIn("native-chrome.js", html)
        chrome = chrome_of(html)
        self.assertEqual((chrome["section"], chrome["title"]), ("apps", "Apps"))
        self.assertEqual([s["label"] for s in chrome["sections"]], ["Apps", "Keywords", "Discover", "Store", "Rivals"])
        self.assertTrue(all(s["url"].startswith("/") for s in chrome["sections"]))
        self.assertTrue(chrome["settings"].startswith("/"))
        # Activity keeps its panel on the page; the To do count stays for the Dock badge, unseen.
        self.assertIn('id="activity-panel"', html)
        self.assertRegex(html, r"<div hidden><span data-todo-count>\d+</span></div>")

    def test_a_settings_page_is_an_ordinary_page_with_its_tabs(self):
        # Owner, 2026-12-18: Settings are pages of the one window, never a window of their own.
        desktop_bridge.register_backend(ToolbarBackend())
        html = self.page(reverse("aso:settings_popularity"))
        chrome = chrome_of(html)
        self.assertEqual((chrome["section"], chrome["title"]), ("settings", "Settings"))
        self.assertNotIn("window", chrome)
        self.assertIn('data-section-tabs="settings"', html)

    def test_every_word_the_toolbar_and_menus_show_reads_without_a_dash(self):
        desktop_bridge.register_backend(ToolbarBackend())
        chrome = chrome_of(self.page(reverse("aso:apps")))
        words = [chrome["title"], chrome["youtube"]["label"], chrome["youtube"]["tip"],
                 chrome["respectlytics"]["label"], chrome["respectlytics"]["tip"]]
        words += [s["label"] for s in chrome["sections"]] + [s["lock"] for s in chrome["sections"]]
        words += [item.get("label", "") for item in chrome["help"]]
        for text in words:
            self.assertEqual(dash_punctuation_in(text), "", text)

    def test_the_links_to_youtube_and_respectlytics_stand_out_in_their_own_colours(self):
        # Owner, 2026-12-18: Respectlytics with its logo, YouTube in its red, in Help and the toolbar.
        desktop_bridge.register_backend(ToolbarBackend())
        chrome = chrome_of(self.page(reverse("aso:apps")))
        logos = [item["logo"] for item in chrome["help"] if item.get("logo")]
        self.assertEqual(logos, ["respectlytics-mark-32.png"])
        self.assertTrue((Path(settings.BASE_DIR) / "static" / "images" / logos[0]).exists())
        try:
            from desktop import native_chrome
        except ImportError:  # AppKit only on a Mac
            return
        image = native_chrome._youtube_image()
        self.assertIsNotNone(image)
        self.assertFalse(image.isTemplate(), "a template image would be drawn grey by the toolbar")
        self.assertIsNotNone(native_chrome._brand_image(logos[0]))
        # Respectlytics also sits beside YouTube in the toolbar, its logo rounded.
        self.assertTrue(chrome["respectlytics"]["url"].startswith("https://"))
        self.assertIsNotNone(native_chrome._brand_image("respectlytics-mark-64.png", 18))

    def test_the_toolbar_ends_with_settings_and_the_app_has_one_window(self):
        try:
            from desktop import native_chrome
        except ImportError:  # AppKit only on a Mac
            return
        source = Path(native_chrome.__file__).read_text()
        self.assertIn('return items + [RELOAD_ID, HELP_ID, SETTINGS_ID]', source)
        self.assertNotIn("create_window", source)


class MacTypeAndPointerTest(TestCase):
    """The Mac app reads at 13 pt with the arrow pointer; a browser keeps 14 px (owner, 2026-12-14)."""

    def html_class(self):
        html = self.client.get(reverse("aso:apps")).content.decode()
        return re.search(r'<html lang="en" class="([^"]*)"', html).group(1)

    def test_the_mac_app(self):
        with override_settings(IS_NATIVE_APP=True):
            self.assertIn("mac-app text-[13px]", self.html_class())

    def test_a_browser(self):
        with override_settings(IS_NATIVE_APP=False):
            classes = self.html_class()
        self.assertIn("text-[14px]", classes)
        self.assertNotIn("mac-app", classes)
