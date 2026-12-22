"""Something working (an AI run, a search, a scan, a read) sits on a ground of its own, so it reads
as apart from the tool around it (owner, 2026-12-14): a card takes .card-running, a part inside a
card .job-row-running. Each place that shows work going on is named here (the Pro build's own in
aso_pro/tests/test_running_ground_pro.py), so a new one cannot be drawn on the plain ground."""

import re
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
RUNNING = re.compile(r"\b(card-running|job-row-running)\b")

# (file, a piece of the element's own tag) that must carry the running ground in its markup.
IN_MARKUP = (
    ("aso/templates/aso/partials/_queue_section.html", 'id="queue-running"'),
    ("aso/templates/aso/partials/search_job_strip.html", 'id="search-job-strip"'),
    ("aso/templates/aso/partials/apps_row.html", "data-reading"),
)
# (script, the element it switches) for the parts that are not always working.
IN_SCRIPT = (
    ("static/js/keyword-search-job.js", "panel.classList.toggle('card-running'"),
    ("static/js/opportunity-scan.js", "card.classList.toggle('card-running'"),
    ("static/js/job-strip.js", "row.classList.toggle('job-row-running'"),
    ("static/js/store.js", "ground.classList.remove('card-running', 'job-row-running')"),
)


def _tag(text: str, marker: str) -> str:
    at = text.index(marker)
    return text[text.rindex("<", 0, at):text.index(">", at)]


class RunningGroundTest(SimpleTestCase):
    def test_the_ground_is_defined_once(self):
        css = (ROOT / "static/css/tailwind.source.css").read_text()
        for name in ("card-running", "job-row-running", "job-row"):
            self.assertEqual(len(re.findall(r"^\s*\." + re.escape(name) + r" \{", css, re.MULTILINE)), 1, name)

    def test_every_place_that_shows_work_carries_it(self):
        for path, marker in IN_MARKUP:
            with self.subTest(path=path, marker=marker):
                self.assertRegex(_tag((ROOT / path).read_text(), marker), RUNNING)
        for path, needle in IN_SCRIPT:
            with self.subTest(path=path):
                self.assertIn(needle, (ROOT / path).read_text())
