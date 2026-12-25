"""An exported file never holds a cell a spreadsheet would run as a formula."""

import csv
import io
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from aso import keyword_labels
from aso.csv_safe import FORMULA_STARTS, safe_cell, safe_row
from aso.models import App, Keyword, SearchResult

JS_DIR = Path(settings.BASE_DIR) / "static" / "js"


class SafeCellTest(SimpleTestCase):
    def test_every_formula_start_becomes_text(self):
        for start in FORMULA_STARTS:
            self.assertEqual(safe_cell(start + "1+1"), "'" + start + "1+1")
        self.assertEqual(safe_cell("  =1+1"), "'  =1+1")

    def test_ordinary_text_and_numbers_stay_as_they_are(self):
        for value in ("photo editor", "", "C++ = fun", "0.08-0.76", -5, -0.5, None):
            self.assertEqual(safe_cell(value), value)


class HistoryExportTest(TestCase):
    def test_no_name_from_outside_reaches_the_file_as_a_formula(self):
        app = App.objects.create(name="+My app")
        keyword = Keyword.objects.create(keyword="=1+1", app=app)
        keyword_labels.add([keyword.pk], "-label")
        SearchResult.objects.create(
            keyword=keyword, country="us", popularity_score=30, difficulty_score=20,
            competitors_data=[{"trackId": 1, "trackName": '=HYPERLINK("x")', "sellerName": "@seller",
                               "primaryGenreName": "=genre", "formattedPrice": "+1",
                               "trackViewUrl": "=url"}],
        )
        for include_apps in ("", "top5"):
            text = self.client.get(
                reverse("aso:export_history_csv"), {"include_apps": include_apps}
            ).content.decode()
            rows = list(csv.reader(io.StringIO(text)))
            row = dict(zip(rows[0], rows[1]))
            self.assertEqual(row["Keyword"], "'=1+1")
            self.assertEqual(row["App"], "'+My app")
            self.assertEqual(row["Labels"], "'-label")
            self.assertEqual(row["Difficulty"], "20")
            for cells in rows:
                for cell in cells:
                    self.assertFalse(cell.startswith(FORMULA_STARTS), cell)
        self.assertEqual(row["Competitor App"], "'=HYPERLINK(\"x\")")
        self.assertEqual(row["Competitor Seller"], "'@seller")


class EveryExportUsesItTest(SimpleTestCase):
    def test_every_row_python_writes_is_made_safe(self):
        for path in Path(settings.BASE_DIR).glob("aso*/**/*.py"):
            if "tests" in path.parts:
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if re.search(r"\.writerows?\(", line):
                    self.assertIn("safe_row(", line, path)

    def test_the_opportunity_file_is_built_by_csv_line_alone(self):
        source = (JS_DIR / "opportunity-scan.js").read_text(encoding="utf-8")
        body = source.split("function exportCsv()")[1].split("var csv =")[0]
        self.assertEqual(body.count("csvLine("), 2)
        self.assertNotIn("join(", body)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PythonJsParityTest(SimpleTestCase):
    def test_the_browser_writes_the_same_cells(self):
        cells = [start + "1+1" for start in FORMULA_STARTS]
        cells += ["  =1", 'say "hi", you', "photo editor", "日本", 12, -5]
        script = (
            "const {csvLine} = require(process.argv[1]);"
            "process.stdout.write(csvLine(JSON.parse(process.argv[2])));"
        )
        out = subprocess.run(
            ["node", "-e", script, str(JS_DIR / "csv-line.js"), json.dumps(cells)],
            capture_output=True, check=True,
        ).stdout.decode("utf-8")
        read_back = next(csv.reader(io.StringIO(out, newline="")))
        self.assertEqual(read_back, [str(cell) for cell in safe_row(cells)])
