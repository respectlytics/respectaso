"""What is left before a screen's main action is one card with one look (owner, 2026-12-22).

aso/left_to_do.py builds it, aso/partials/left_to_do.html is the only place it is drawn,
static/js/left-to-do.js keeps it in step, and every page that draws it loads that script.
The screens that use it are tested in aso_pro/tests/test_left_to_do_screens.py.

Free-tier test: no aso_pro import; it runs in the public repository too.
"""

import re
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase

from aso.left_to_do import checklist, item

BASE = Path(settings.BASE_DIR)
PARTIAL = "aso/templates/aso/partials/left_to_do.html"
SCRIPT = "static/js/left-to-do.js"
DIRS = ("aso/templates", "aso_pro/templates", "_public_overrides", "static/js")


def files():
    for folder in DIRS:
        root = BASE / folder
        if root.is_dir():
            for path in sorted(root.rglob("*")):
                if path.suffix in (".html", ".js") and ".min." not in path.name:
                    yield path


class LeftToDoTest(SimpleTestCase):
    def _two(self, first_done=False):
        return checklist("x-todo", "draft", [
            item("languages", "Choose the languages", done=first_done, button="Choose languages…",
                 dialog="x-dialog"),
            item("brand", "Choose where the brand goes", button="Choose…", click="[data-brand-open]"),
        ], noun="choice", gate="#x-draft")

    def test_the_title_counts_what_is_left(self):
        self.assertEqual(self._two()["title"], "Before you draft: 2 choices left")
        self.assertEqual(self._two(first_done=True)["title"], "Before you draft: 1 choice left")
        self.assertEqual(checklist("y", "start", [item("ai", "Choose an AI provider")])["title"],
                         "Before you start: 1 step left")

    def test_the_first_open_item_leads(self):
        html = render_to_string(PARTIAL.split("templates/")[1], {"todo": self._two(first_done=True)})
        rows = re.findall(r'<li class="left-to-do-row( is-done)?" data-left-item="(\w+)"(.*?)</li>', html, re.DOTALL)
        self.assertEqual([(done, key) for done, key, _ in rows], [(" is-done", "languages"), ("", "brand")])
        self.assertIn('class="btn-primary left-to-do-act"', rows[1][2])
        self.assertIn('class="btn-secondary left-to-do-act"', rows[0][2])
        self.assertIn('data-left-dialog="x-dialog"', rows[0][2])
        self.assertIn('data-left-click="[data-brand-open]"', rows[1][2])
        self.assertIn('data-gate="#x-draft"', html)
        self.assertNotIn("left-to-do hidden", html)

    def test_it_is_kept_hidden_once_nothing_is_left(self):
        done = checklist("z", "draft", [item("a", "A", done=True)])
        html = render_to_string(PARTIAL.split("templates/")[1], {"todo": done})
        self.assertIn('class="left-to-do hidden"', html)     # drawn, so it can come back if undone

    def test_it_is_drawn_only_by_its_partial(self):
        others = []
        for path in files():
            rel = str(path.relative_to(BASE))
            if rel in (PARTIAL, SCRIPT):
                continue
            text = path.read_text(encoding="utf-8")
            if re.search(r'class="left-to-do\b|data-left-to-do|data-left-item', text):
                others.append(rel)
        self.assertEqual(others, [], "Draw it with {% include \"aso/partials/left_to_do.html\" %}")

    def test_every_page_that_draws_it_loads_its_script(self):
        missing = []
        for path in files():
            text = path.read_text(encoding="utf-8")
            if 'include "aso/partials/left_to_do.html"' in text and "js/left-to-do.js" not in text:
                missing.append(str(path.relative_to(BASE)))
        self.assertEqual(missing, [])

    def test_it_has_one_look(self):
        css = (BASE / "static/css/tailwind.source.css").read_text(encoding="utf-8")
        for name in ("left-to-do", "left-to-do-title", "left-to-do-row", "left-to-do-mark", "left-to-do-act"):
            self.assertRegex(css, rf"\.{name} \{{ @apply ")
        # Thin (owner, 2026-12-22): small padding, a 13 px title (text-sm), 16 px marks.
        self.assertRegex(css, r"\.left-to-do \{ @apply [^}]*\bpx-3 py-2\b")
        self.assertRegex(css, r"\.left-to-do-mark \{ @apply [^}]*\bh-\[16px\] w-\[16px\]")
        self.assertRegex(css, r"\.left-to-do-title \{ @apply [^}]*\btext-sm\b")
