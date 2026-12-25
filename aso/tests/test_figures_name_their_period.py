"""Every ratings and installs figure says which period it covers, on every tab (owner, 2026-12-22).

A table head naming a rating, a number of ratings, an average or installs carries the period
under its label (the ``period`` tag, aso/periods.py); a figure said in a line ("1,234 ratings")
says it in words (``period_word``). The Store and Apps figures that follow a period picker take
the picker's period and are listed below with the reason.
"""

import re
from pathlib import Path

from django.conf import settings
from django.template import Context, Template
from django.test import SimpleTestCase

from aso.periods import ALL_TIME, MOSTLY_RECENT, PERIODS

ROOT = Path(settings.BASE_DIR)
SOURCES = [*ROOT.glob("aso/templates/**/*.html"), *ROOT.glob("aso_pro/templates/**/*.html"),
           *ROOT.glob("static/js/*.js")]

HEAD = re.compile(r"<th\b[^>]*>(.*?)</th>", re.DOTALL)
FIGURE = re.compile(r"^\s*(# Ratings|Avg\. Rating|Ratings?|Average|Installs)\b")
MARKED = ("{% period ", "${PERIOD_")

# file: why its figures need no word of their own
PICKER = {
    "aso_pro/templates/aso_pro/store/results_play.html": "Installs by country follow the period picker",
    "aso/templates/aso/play_store_preview.html": "the sample's figures say Last 28 days beside them",
}


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


class FiguresNameTheirPeriodTest(SimpleTestCase):
    def test_every_figure_column_names_its_period(self):
        missing = []
        for path in SOURCES:
            if _rel(path) in PICKER:
                continue
            for cell in HEAD.findall(path.read_text()):
                text = re.sub(r"<[^>]+>", "", cell)
                if FIGURE.match(text) and not any(m in cell for m in MARKED):
                    missing.append(f"{_rel(path)}: {text.strip()[:40]}")
        self.assertEqual(missing, [], "a ratings or installs column without its period (aso/periods.py)")

    def test_every_rating_count_in_a_line_names_its_period(self):
        missing = [f"{_rel(p)}:{n}" for p in SOURCES for n, line in enumerate(p.read_text().splitlines(), 1)
                   if "rating_count" in line and "toLocaleString" in line and "period_word" not in line]
        self.assertEqual(missing, [])

    def test_the_picker_exceptions_still_hold_a_figure(self):
        # The open source edition holds no aso_pro/ files, so only the exceptions present are read.
        for name in [n for n in PICKER if (ROOT / n).exists()]:
            text = (ROOT / name).read_text()
            self.assertTrue(any(FIGURE.match(re.sub(r"<[^>]+>", "", c)) for c in HEAD.findall(text)), name)

    def test_the_tag_draws_the_word_and_its_tip(self):
        html = Template('{% load aso_tags %}{% period "app_store" %}|{% period "google_play" %}'
                        '|{% period "google_play_rating" %}|{% period_word "app_store" %}').render(Context())
        store, play, play_rating, word = html.split("|")
        self.assertIn(f">{ALL_TIME}</span>", store)
        self.assertIn('tabindex="0"', store)
        self.assertIn(PERIODS["app_store"][1], store)
        self.assertEqual(play, f'<span class="period">{ALL_TIME}</span>')
        self.assertIn(f">{MOSTLY_RECENT}</span>", play_rating)
        self.assertEqual(word, ALL_TIME)

    def test_the_opportunity_page_hands_its_script_the_word(self):
        js = (ROOT / "static/js/opportunity-scan.js").read_text()
        page = (ROOT / "aso/templates/aso/opportunity.html").read_text()
        self.assertIn("getElementById('period-app-store')", js)
        self.assertIn('<template id="period-app-store">{% period "app_store" %}</template>', page)
