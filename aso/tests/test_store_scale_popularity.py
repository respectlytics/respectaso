"""The fourth popularity study: store scale (STORE_SCALE_POPULARITY_PLAN.md).

The estimate sat 15 to 20 points below Apple in small stores, English and
local terms alike, because it reads rating counts at US scale while Apple
scores every store on its own scale.
"""

import json
import math
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from aso import countries
from aso.management.commands import apple_estimator_study as study
from aso.services import PopularityEstimator, store_market_log


def apps(*names, ratings=50_000):
    return [{"trackName": name, "userRatingCount": ratings, "primaryGenreName": "Games"} for name in names]


class StoreMarketLogTest(SimpleTestCase):
    def test_the_us_and_unknown_codes_are_zero(self):
        self.assertEqual(store_market_log("us"), 0.0)
        self.assertEqual(store_market_log("zz"), 0.0)
        self.assertEqual(store_market_log(""), 0.0)

    def test_a_small_store_is_its_market_size(self):
        self.assertAlmostEqual(store_market_log("gr"), math.log10(countries.get("gr").market))
        self.assertLess(store_market_log("gr"), store_market_log("de") < 0)

    def test_it_is_a_component_and_unweighted(self):
        components = PopularityEstimator().signal_components(apps("A", "B"), "games", "gr")
        self.assertEqual(components["x_market"], store_market_log("gr"))
        self.assertNotIn("x_market", PopularityEstimator.V2_WEIGHTS)


class AtUsScaleTest(SimpleTestCase):
    def test_ratings_are_divided_by_the_market(self):
        scaled = study._at_us_scale(apps("A", ratings=1000), "gr")
        self.assertAlmostEqual(scaled[0]["userRatingCount"], 1000 / countries.get("gr").market)
        self.assertEqual(study._at_us_scale(apps("A", ratings=1000), "us")[0]["userRatingCount"], 1000)


class BeyondRankSampleTest(SimpleTestCase):
    def test_only_terms_below_the_rank_and_not_excluded(self):
        rows = [{"term": f"t{i:04d}", "popularity": 100 - i // 60} for i in range(700)]
        rows.append({"term": "t0650", "popularity": 1})  # a term's best value counts
        sample = study.beyond_rank_sample("us", rows, {"t0600"}, 42)
        self.assertEqual(len(sample), study.BEYOND_TERMS)
        self.assertTrue(all(item["rank"] > study.BEYOND_RANK for item in sample))
        self.assertNotIn("t0600", {item["term"] for item in sample})
        self.assertEqual(sample, study.beyond_rank_sample("us", rows, {"t0600"}, 42))


class ScaleStudyJudgeTest(SimpleTestCase):
    """The judge on a small synthetic cache: fits only x_market, reports
    every gate, decides as registered."""

    def write(self, path, items):
        path.write_text(json.dumps(items), encoding="utf-8")

    def items(self, country, apple, n=20, negatives=4):
        out = []
        for i in range(n + negatives):
            head = i < n
            out.append({"term": f"word{i} app", "apple": apple if head else None, "local": i % 2 == 0,
                        "kind": "head" if head else "neg", "country": country, "week": "2026-11-22",
                        "competitors": apps(f"Word{i} App", "Other", ratings=5_000 if head else 50)})
        return out

    def test_fits_x_market_and_reports_every_gate(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            train, folder = Path(a), Path(b)
            floors = {}
            for country, apple in (("us", 45), ("gr", 62), ("hu", 63), ("de", 52)):
                self.write(train / f"{country}.json", self.items(country, apple))
                floors[country] = {"week": "2026-11-22", "floor": 40, "rows": 500}
            self.write(train / "floors.json", floors)
            for country in study.SCALE_HELD_OUT:
                self.write(folder / f"{country}.json", self.items(country, 60, n=6, negatives=2))
            for country in study.SCALE_BEYOND:
                self.write(folder / f"{country}_beyond.json", self.items(country, 48, n=4, negatives=0))
            lines = []
            with mock.patch.object(study, "_week_floors", return_value=dict.fromkeys(study.SCALE_HELD_OUT, 40)):
                results = study.judge_scale_study(folder, train, 42, lines.append)
        shipped = PopularityEstimator.V2_WEIGHTS
        self.assertEqual(results["M2"]["weights"], shipped)
        for name in ("M1", "M3"):
            self.assertEqual(set(results[name]["weights"]) - set(shipped), {"x_market"})
            self.assertEqual({k: v for k, v in results[name]["weights"].items() if k in shipped}, shipped)
        # Small stores sit far above the shipped estimate here: x_market earns a negative weight
        # (log10 market is negative), which lifts them.
        self.assertLess(results["M1"]["weights"]["x_market"], 0)
        self.assertEqual(results["M1"]["us"], results["shipped"]["us"])
        text = "\n".join(lines)
        for gate in ("G1", "G2", "G3", "G4", "G5", "G6"):
            self.assertIn(gate, text)


class ScaleStudyDecisionTest(SimpleTestCase):
    def results(self, **passing):
        mae = {"M1": 6.5, "M2": 7.0, "M3": 5.0}
        return {n: {"passes": passing.get(n, False), "mae": m} for n, m in mae.items()}

    def test_the_unfitted_one_within_a_point(self):
        r = self.results(M1=True, M2=True)
        self.assertEqual(study.decide_scale_study(r), "M2")

    def test_the_better_one_beyond_a_point(self):
        self.assertEqual(study.decide_scale_study(self.results(M1=True, M2=True, M3=True)), "M3")

    def test_none_passing(self):
        self.assertIsNone(study.decide_scale_study(self.results()))


class BelowListSampleTest(SimpleTestCase):
    def test_neighbour_terms_absent_from_the_store_and_short(self):
        own = {"maps", "weather"}
        neighbours = {"de": {"maps", "wetter app", "a b c d", "bahn"}, "fr": {"meteo", "weather"}}
        sample = study.below_list_sample("at", own, neighbours, 42, 4)
        terms = {item["term"] for item in sample}
        self.assertEqual(terms, {"wetter app", "bahn", "meteo"})
        self.assertTrue(all(item["apple"] is None and item["kind"] == "below_list" for item in sample))


class FloorStudyDecisionTest(SimpleTestCase):
    def test_f1_unless_f2_is_more_than_a_point_better(self):
        self.assertEqual(study.decide_floor_study({"F1": {"passes": True, "mae": 6.0},
                                                   "F2": {"passes": True, "mae": 5.5}}), "F1")
        self.assertEqual(study.decide_floor_study({"F1": {"passes": True, "mae": 6.0},
                                                   "F2": {"passes": True, "mae": 4.5}}), "F2")
        self.assertEqual(study.decide_floor_study({"F1": {"passes": False, "mae": 6.0},
                                                   "F2": {"passes": True, "mae": 5.9}}), "F2")
        self.assertIsNone(study.decide_floor_study({"F1": {"passes": False, "mae": 6.0},
                                                    "F2": {"passes": False, "mae": 5.0}}))


class OffersCompletionTest(SimpleTestCase):
    """The sixth study's guard (STORE_SCALE_POPULARITY_PLAN.md section 8)."""

    def test_completions_of_what_was_typed(self):
        from aso.suggestions import offers_completion

        self.assertTrue(offers_completion("you", ["youtube", "youtube music"]))
        self.assertTrue(offers_completion("couponbird", ["couponbirds: deals"]))
        self.assertTrue(offers_completion("budget app", ["budget app for free"]))
        self.assertTrue(offers_completion("παιχνιδια", ["Παιχνίδια χωρίς ίντερνετ"]))
        self.assertTrue(offers_completion("swensen’s", ["swensen's"]))
        self.assertTrue(offers_completion("", []))

    def test_no_completion(self):
        from aso.suggestions import offers_completion

        self.assertFalse(offers_completion("dkjhdfkdf", []))
        self.assertFalse(offers_completion("vubo", ["vrbo", "cubo rubik", "yubo"]))
        self.assertFalse(offers_completion("belair direct", ["belairdirect"]))
        self.assertFalse(offers_completion("maps for seniors", ["maps", "maps app"]))

    def test_a_failed_call_is_none_not_empty(self):
        import requests

        from aso.suggestions import fetch_suggestions

        with mock.patch("aso.suggestions.requests.get", side_effect=requests.ConnectionError):
            self.assertIsNone(fetch_suggestions("maps", 143441))
        response = mock.Mock(status_code=503, content=b"")
        with mock.patch("aso.suggestions.requests.get", return_value=response):
            self.assertIsNone(fetch_suggestions("maps", 143441))

    def test_it_reads_the_plist(self):
        import plistlib

        from aso.suggestions import fetch_suggestions

        body = plistlib.dumps({"title": "Suggestions", "hints": [{"term": "maps", "url": "x"}, {"term": "maps app"}]})
        with mock.patch("aso.suggestions.requests.get", return_value=mock.Mock(status_code=200, content=body)):
            self.assertEqual(fetch_suggestions("map", 143441), ["maps", "maps app"])


class GuardStudyTest(SimpleTestCase):
    def test_gibberish_is_seeded_and_of_four_kinds(self):
        a = study.gibberish_sample(1, 3)
        self.assertEqual(a, study.gibberish_sample(1, 3))
        self.assertEqual({m["kind"] for m in a}, {"gib_letters", "gib_mash", "gib_pronounceable", "gib_two_words"})
        self.assertEqual(len(a), 12)

    def test_the_guard_does_not_apply_when_the_call_failed(self):
        self.assertIsNone(study.guard_blank({"term": "maps", "hints": None}))
        self.assertTrue(study.guard_blank({"term": "dkjhdfkdf", "hints": []}))
        self.assertFalse(study.guard_blank({"term": "map", "hints": ["maps"]}))
