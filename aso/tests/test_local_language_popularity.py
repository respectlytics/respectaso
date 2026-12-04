"""Local-language keywords outside English stores
(docs/development/LOCAL_LANGUAGE_POPULARITY_PLAN.md).

On 2026-12-03 the estimate underrated local terms in small non-English
stores by 8 to 22 points against Apple's own numbers: "παιχνιδια" did not
match an app named "Παιχνίδια", and few localized app names read as low
demand. Names are now matched with accents aside (aso.words.fold), and the
estimate knows the storefront (store_language_gap).
"""

import json
import tempfile
import unicodedata
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from aso.management.commands import apple_estimator_study as study
from aso.models import Keyword, OpportunityScan, OpportunityScanResult, SearchResult
from aso.services import PopularityEstimator, _keyword_title_evidence, store_language_gap
from aso.tests.test_apple_ads_storage import StorageTestBase
from aso.words import fold, fold_with_origin, origin_span


def apps(*names, ratings=50_000):
    return [{"trackName": name, "userRatingCount": ratings, "primaryGenreName": "Games",
             "sellerName": "Studio"} for name in names]


class FoldTest(SimpleTestCase):
    def test_latin_and_greek_accents_fold(self):
        self.assertEqual(fold("Παιχνίδια Χωρίς Ίντερνετ"), "παιχνιδια χωρισ ιντερνετ")
        self.assertEqual(fold("Calendário"), "calendario")
        self.assertEqual(fold("Počasí ČHMÚ"), "pocasi chmu")
        self.assertEqual(fold("İstanbul"), "istanbul")

    def test_letters_typed_another_way(self):
        self.assertEqual(fold("Straße"), "strasse")
        self.assertEqual(fold("ΧΑΡΤΗΣ"), "χαρτησ")

    def test_composed_and_decomposed_spellings_are_one(self):
        self.assertEqual(fold(unicodedata.normalize("NFD", "Calendário")), fold("Calendário"))

    def test_other_scripts_keep_their_marks(self):
        for text in ("สวัสดี", "शेयर बाजार", "йога їжа", "ゲーム", "ألعاب"):
            self.assertEqual(fold(text), text.lower(), text)

    def test_every_folded_letter_knows_where_it_came_from(self):
        for text in ("Straße", "Calendário", unicodedata.normalize("NFD", "Ίντερνετ x")):
            folded, origin = fold_with_origin(text)
            self.assertEqual(len(folded), len(origin))
            self.assertEqual(folded, fold(text))
        text = unicodedata.normalize("NFD", "Calendário x")
        folded, origin = fold_with_origin(text)
        start = folded.index("calendario")
        self.assertEqual(text[slice(*origin_span(text, origin, start, start + 10))],
                         unicodedata.normalize("NFD", "Calendário"))


class TitleMatchIgnoresAccentsTest(SimpleTestCase):
    def test_unaccented_keyword_matches_accented_names(self):
        self.assertTrue(_keyword_title_evidence("παιχνιδια", "Παιχνίδια Χωρίς Ίντερνετ")["exact_phrase"])
        self.assertTrue(_keyword_title_evidence("calendario", "Calendário Menstrual")["exact_phrase"])
        self.assertTrue(_keyword_title_evidence("χαρτης πολης", "Πόλης Χάρτης")["all_words"])

    def test_accented_keyword_matches_plain_names(self):
        self.assertTrue(_keyword_title_evidence("calendário", "Calendario Pro")["exact_phrase"])

    def test_accents_aside_only_whole_words_count(self):
        """2026-12-03: folded, the Turkish "aç" counted "Traffic Racer" and
        "CoinMarketCap" as carrying it, and its difficulty went from 49 to 73."""
        self.assertFalse(_keyword_title_evidence("aç", "Traffic Racer")["exact_phrase"])
        self.assertFalse(_keyword_title_evidence("aç", "CoinMarketCap: Crypto Tracker")["exact_phrase"])
        self.assertTrue(_keyword_title_evidence("ac", "Kapıyı Aç")["exact_phrase"])

    def test_a_match_as_spelled_counts_as_it_always_did(self):
        # Inside a word, as the shipped weights were fitted (a separate question).
        self.assertTrue(_keyword_title_evidence("art", "Start Drawing")["exact_phrase"])
        self.assertTrue(_keyword_title_evidence("cap", "CapCut")["exact_phrase"])

    def test_cyrillic_letters_are_not_accents(self):
        self.assertFalse(_keyword_title_evidence("иога", "Йога")["exact_phrase"])


class StoreLanguageSignalTest(SimpleTestCase):
    def test_which_stores_carry_it(self):
        for country in ("us", "gb", "au"):
            self.assertEqual(store_language_gap(country), 0.0, country)
        for country in ("gr", "cz", "jp", "de"):
            self.assertEqual(store_language_gap(country), 1.0, country)
        self.assertEqual(store_language_gap("zz"), 0.0)  # unknown: English, the fallback

    def test_it_counts_how_few_names_carry_the_keyword(self):
        estimator = PopularityEstimator()
        no_names = apps("Puzzle Quest", "Block Blast", "Royal Match")
        all_names = apps("Παιχνίδια 1", "Παιχνίδια 2", "Παιχνίδια 3")
        gap = estimator.signal_components(no_names, "παιχνιδια", "gr")
        self.assertEqual(gap["x_store_gap"], 1.0)
        self.assertAlmostEqual(gap["x_store_gap_mag"], gap["x_leader_mag_smooth"])
        self.assertEqual(estimator.signal_components(all_names, "παιχνιδια", "gr")["x_store_gap"], 0.0)
        us = estimator.signal_components(no_names, "games", "us")
        self.assertEqual((us["x_store_gap"], us["x_store_gap_mag"]), (0.0, 0.0))

    def test_an_english_store_does_not_move_whatever_its_weight(self):
        estimator = PopularityEstimator()
        competitors = apps("Puzzle Quest", "Block Blast", "Royal Match")
        before = {c: estimator.estimate(competitors, "games", c) for c in ("us", "zz", "gr")}
        weights = {**estimator.V2_WEIGHTS, "x_store_gap": 10.0}
        with mock.patch.object(PopularityEstimator, "V2_WEIGHTS", weights):
            after = {c: estimator.estimate(competitors, "games", c) for c in ("us", "zz", "gr")}
        self.assertEqual(after["us"], before["us"])
        self.assertEqual(after["zz"], before["zz"])
        self.assertEqual(after["gr"], min(100, before["gr"] + 10))


class RescoreUsesEachRowsStoreTest(StorageTestBase):
    databases = "__all__"

    def test_history_and_country_scans_are_rescored_in_their_own_store(self):
        from aso.popularity import recalculate_stored_popularity

        competitors = apps("Puzzle Quest", "Block Blast", "Royal Match")
        result = SearchResult.objects.create(
            keyword=Keyword.objects.create(keyword="παιχνιδια"), country="gr",
            difficulty_score=30, popularity_score=1, competitors_data=competitors,
        )
        scan = OpportunityScan.objects.create(keyword="παιχνιδια", countries=["gr", "us"])
        scanned = {c: OpportunityScanResult.objects.create(
            scan=scan, country=c, order_index=i, keyword_text="παιχνιδια",
            popularity_score=1, competitors_data=competitors,
        ) for i, c in enumerate(("gr", "us"))}
        weights = {**PopularityEstimator.V2_WEIGHTS, "x_store_gap": 10.0}
        with mock.patch.object(PopularityEstimator, "V2_WEIGHTS", weights):
            recalculate_stored_popularity()
            expected = {c: PopularityEstimator().estimate(competitors, "παιχνιδια", c) for c in ("gr", "us")}
        self.assertNotEqual(expected["gr"], expected["us"])
        result.refresh_from_db()
        self.assertEqual(result.popularity_score, expected["gr"])
        for country, row in scanned.items():
            row.refresh_from_db()
            self.assertEqual(row.popularity_score, expected[country], country)


class LocalStudyJudgeTest(SimpleTestCase):
    """The judge on a small synthetic cache: splits, fits only the new
    weights, applies the gates and picks as registered."""

    def cache(self, folder):
        for country in study.LOCAL_TARGETS + study.LOCAL_GUARDS:
            items = []
            for n in range(40):
                local = country not in ("us",) and n % 2 == 0
                term = f"{country}λεξη{n}" if local else f"word{n} app"
                names = (f"Other {n}", "Block Blast", "Royal Match") if local else (term.title(), "Block Blast", "Puzzle")
                apple = None if n >= 36 else (60 if local else 45)
                items.append({"term": term, "apple": apple, "local": local, "kind": "head" if apple else "negative",
                              "country": country, "week": "2026-11-15", "competitors": apps(*names)})
            (folder / f"{country}.json").write_text(json.dumps(items), encoding="utf-8")

    def test_fits_only_the_new_weights_and_reports_every_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.cache(folder)
            lines = []
            floors = dict.fromkeys(study.LOCAL_TARGETS + study.LOCAL_GUARDS, 5)
            with mock.patch.object(study, "_week_floors", return_value=floors):
                results = study.judge_local_study(folder, 42, lines.append)
        shipped = PopularityEstimator.V2_WEIGHTS
        self.assertEqual(results["F"]["weights"], shipped)
        self.assertEqual(set(results["L1"]["weights"]) - set(shipped), {"x_store_gap"})
        self.assertEqual(set(results["L2"]["weights"]) - set(shipped), {"x_store_gap", "x_store_gap_mag"})
        for name in ("L1", "L2"):
            self.assertEqual({k: v for k, v in results[name]["weights"].items() if k in shipped}, shipped)
        # Local terms sit far above the shipped estimate here: the store gap earns weight.
        self.assertGreater(results["L1"]["weights"]["x_store_gap"], 0)
        self.assertLess(results["L1"]["local_mae"], results["shipped"]["local_mae"])
        text = "\n".join(lines)
        for gate in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "difficulty"):
            self.assertIn(gate, text)
        self.assertIn(results["winner"], (None, "F", "L1", "L2", "L1n", "L2n"))


class LocalStudyBaselineTest(SimpleTestCase):
    def test_without_folding_is_matching_as_shipped(self):
        """The judge's baseline must not fold anywhere: on 2026-12-03 the
        whole-word check in aso.words still folded and the baseline came
        out identical to the candidate."""
        item = {"term": "aç", "country": "tr", "competitors": apps("Kapıyı Aç", "Traffic Racer", "Ac Remote")}
        with study._without_folding():
            self.assertFalse(_keyword_title_evidence("ac", "Kapıyı Aç")["exact_phrase"])
            self.assertFalse(_keyword_title_evidence("παιχνιδια", "Παιχνίδια")["exact_phrase"])
        self.assertTrue(_keyword_title_evidence("ac", "Kapıyı Aç")["exact_phrase"])
        estimator = PopularityEstimator()
        self.assertNotEqual(study._components(estimator, item, False), study._components(estimator, item, True))


class LocalStudyDecisionTest(SimpleTestCase):
    def results(self, **passing):
        mae = {"F": 10, "L1": 7.5, "L2": 7, "L1n": 8, "L2n": 6}
        return {n: {"passes": passing.get(n, False), "local_mae": m} for n, m in mae.items()}

    def test_the_simpler_one_within_a_point(self):
        self.assertEqual(study.decide_local_study(self.results(F=True, L1=True, L2=True)), "L1")

    def test_the_better_one_beyond_a_point(self):
        r = self.results(F=True, L1=True, L2=True)
        r["L2"]["local_mae"] = 5
        self.assertEqual(study.decide_local_study(r), "L2")

    def test_folding_alone_when_no_signal_passes(self):
        self.assertEqual(study.decide_local_study(self.results(F=True)), "F")

    def test_without_folding_only_when_folding_fails(self):
        self.assertEqual(study.decide_local_study(self.results(L1=True, L2n=True)), "L2n")
        self.assertIsNone(study.decide_local_study(self.results(L1=True, L2=True)))
