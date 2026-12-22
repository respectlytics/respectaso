"""Every explainer has one look (owner, 2026-12-21).

A card that explains the tool or shows invented apps, never the reader's own (a tab's explainer,
What connecting gives you, a walkthrough, a locked preview's sample) sits on .card-explainer, so
it never reads as one of the cards holding the reader's data; a folded explainer is the How it
works link beside the page title, never a card (aso/partials/store_intro.html, explainer_link.html).
"""
import re
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
# Every template whose cards explain the tool or show invented apps: each of its cards is an explainer.
EXPLAINERS = {
    "aso/templates/aso/partials/store_intro.html",           # a tab's explainer
    "aso/templates/aso/partials/play_why.html",              # What connecting gives you, Google Play
    "aso_pro/templates/aso_pro/settings_asc.html",           # What connecting gives you, App Store (#asc-why)
    "aso_pro/templates/aso_pro/_includes/play_samples_card.html",
    "aso_pro/templates/aso_pro/store/how.html",              # the walkthrough
    "aso/templates/aso/store_preview.html",                  # the samples of locked or unconnected pages
    "aso/templates/aso/play_store_preview.html",
    "aso/templates/aso/play_keywords_preview.html",
    "aso/templates/aso/play_rivals_preview.html",
    "aso/templates/aso/ai_tool_preview.html",
    "aso/templates/aso/partials/rival_tracker_preview.html",
    "aso/templates/aso/partials/top_terms_preview.html",
    "aso/templates/aso/partials/store_results_sample.html",
    "aso/templates/aso/partials/apps_pro_sample.html",
    "aso/templates/aso/partials/play_market_body.html",      # the Google Play market page, live=False
    "aso/templates/aso/partials/verdict_card.html",          # What we found, locked=True in a preview
}
# Templates that also hold the reader's own cards: only these sections are explainers.
MIXED = {"aso_pro/templates/aso_pro/settings_asc.html": ['id="asc-why"'],
         "aso/templates/aso/partials/play_market_body.html": [],
         "aso/templates/aso/partials/verdict_card.html": []}
CARD = re.compile(r'class="(?:[^"]*\s)?card(?:\s|")')
# The open-source edition ships without aso_pro: it checks the explainers it has.
PRESENT = {p for p in EXPLAINERS if (ROOT / p).exists()}
ASC = "aso_pro/templates/aso_pro/settings_asc.html"
HEADER = ROOT / "aso_pro/templates/aso_pro/store/_header.html"


def _templates():
    for folder in ("aso/templates", "aso_pro/templates"):
        if (ROOT / folder).is_dir():
            yield from (ROOT / folder).rglob("*.html")


class ExplainerLookTest(SimpleTestCase):
    def test_every_explainer_and_sample_card_sits_on_the_explainer_ground(self):
        for path in PRESENT:
            text = (ROOT / path).read_text()
            self.assertIn("card-explainer", text, path)
            if path not in MIXED:
                self.assertIsNone(CARD.search(text), f"{path}: a plain card among explainers")
        for marker in MIXED[ASC] if ASC in PRESENT else []:
            text = (ROOT / ASC).read_text()
            self.assertIn("card-explainer", text.split(marker)[0].rsplit("<section", 1)[1])
        market = (ROOT / "aso/templates/aso/partials/play_market_body.html").read_text()
        self.assertNotIn('class="card ', market)                       # each card: live or sample
        verdict = (ROOT / "aso/templates/aso/partials/verdict_card.html").read_text()
        self.assertIn('{% if locked %}card-explainer{% else %}card{% endif %}', verdict)

    def test_the_explainer_ground_is_used_only_by_explainers(self):
        users = {str(p.relative_to(ROOT)) for p in _templates() if "card-explainer" in p.read_text()}
        self.assertEqual(users, PRESENT)

    def test_a_tab_explainer_stands_alone_and_its_fold_is_the_title_link(self):
        for p in _templates():
            text = p.read_text()
            if 'include "aso/partials/store_intro.html"' not in text:
                continue
            include = text.split('include "aso/partials/store_intro.html"')[0].rsplit("\n", 1)[1]
            self.assertIn("{% if explainer_id %}", include, p)               # never inside another card
        if HEADER.exists():
            self.assertIn('include "aso/partials/explainer_link.html" with target=explainer_id', HEADER.read_text())
        link = (ROOT / "aso/templates/aso/partials/explainer_link.html").read_text()
        self.assertIn('class="link ', link)
        self.assertIn(">How it works</button>", link)


class EveryHideIsKeptTest(SimpleTestCase):
    """Whatever a person hides stays hidden after a tab change and a restart (owner, 2026-12-21):
    every X on a notice the page draws from what is stored carries the key it is kept under, and
    a tab explainer's Hide is kept (aso.store_preview.intro_open)."""

    # Notices that say what just happened in this page view and are gone on the next one anyway.
    PASSING = frozenset({"aso/templates/aso/partials/notice_live.html", "aso/templates/aso/partials/error_details.html",
               "aso/templates/aso/partials/settings_message.html", "aso/templates/aso/partials/notice_close.html",
               "aso/templates/aso/partials/icon_x.html"})

    def test_every_x_carries_its_key(self):
        include = re.compile(r'{%\s*include\s+"aso/partials/notice_close.html"([^%]*)%}')
        for path in _templates():
            name = str(path.relative_to(ROOT))
            if name in self.PASSING:
                continue
            for found in include.finditer(path.read_text()):
                self.assertRegex(found.group(1), r"\b(dismiss|url)=", f"{name}: an X whose closing is forgotten")

    def test_a_tab_explainers_hide_is_kept(self):
        intro = (ROOT / "aso/templates/aso/partials/store_intro.html").read_text()
        self.assertIn('data-intro-hide="intro:{{ intro_id }}"', intro)
        self.assertIn("Notice.dismiss([toggle.dataset.introHide])", (ROOT / "static/js/store.js").read_text())
