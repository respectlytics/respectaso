"""Each storefront on its own scale, and no popularity for a keyword nobody
searches (STORE_SCALE_POPULARITY_PLAN.md sections 6 to 10).

The estimate is raised by the storefront's floor minus the US floor
(services.store_shift), and a keyword the App Store's search suggestions do
not complete gets no estimate (aso/suggestions.py), asked once a day beside
the day's search. Apple's own value for a listed term still wins.

Free-tier test: no aso_pro import.
"""

import os
from unittest import mock

from django.test import SimpleTestCase, TestCase

from aso import countries, day_reads, suggestions
from aso.apple_ads import storage
from aso.models import App, Keyword, KeywordDayRead, OpportunityScan, OpportunityScanResult, SearchResult
from aso.popularity import (
    SOURCE_APPLE,
    maybe_repair_completions,
    recalculate_stored_popularity,
    repair_stored_completions,
    resolve_popularity,
)
from aso.services import PopularityEstimator, store_shift

from .helpers import ranked_search


def apps(n=10, ratings=50_000):
    return [{"trackId": 1000 + i, "trackName": f"Habit App {i}", "userRatingCount": ratings,
             "primaryGenreName": "Productivity", "averageUserRating": 4.5} for i in range(n)]


class AskingApple:
    """Lets ``completion`` ask (the test runner turns it off) while the
    suggestions call itself is faked."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        os.environ.pop("RESPECTASO_NO_SUGGESTIONS", None)
        self.addCleanup(patcher.stop)
        suggestions._health.clear()
        self.addCleanup(suggestions._health.clear)


class StoreScaleTest(SimpleTestCase):
    def test_every_storefront_has_a_floor_and_the_us_is_the_bottom(self):
        us = countries.get("us")
        self.assertEqual((us.floor, us.floor_source), (40, "apple"))
        self.assertTrue(countries.FLOORS_WEEK)
        for entry in countries._TABLE:
            with self.subTest(entry.code):
                self.assertIn(entry.floor_source, ("apple", "predicted"))
                self.assertGreaterEqual(entry.floor, us.floor)
                self.assertLessEqual(entry.floor, 100)

    def test_verified_storefront_ids_are_unique(self):
        ids = [c.storefront for c in countries._TABLE if c.storefront]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(countries.get("us").storefront, 143441)

    def test_the_shift_is_the_floor_above_the_us(self):
        self.assertEqual(store_shift("us"), 0)
        self.assertEqual(store_shift("zz"), 0)
        self.assertEqual(store_shift(""), 0)
        self.assertEqual(store_shift("cy"), countries.get("cy").floor - 40)
        self.assertGreater(store_shift("cy"), 20)  # uncapped (owner, 2026-12-04)

    def test_the_estimate_moves_by_the_shift_and_the_us_does_not_move(self):
        estimator = PopularityEstimator()
        few = apps(4, ratings=200)
        with mock.patch("aso.services.store_shift", return_value=0):
            unshifted = estimator.estimate(few, "habit app", "cy")
            us_before = estimator.estimate(few, "habit app", "us")
        self.assertEqual(estimator.estimate(few, "habit app", "cy"), min(100, unshifted + store_shift("cy")))
        self.assertEqual(estimator.estimate(few, "habit app", "us"), us_before)


    def test_a_popularity_converts_to_searches_the_same_whichever_source_gave_it(self):
        # Chosen in STORE_SCALE_POPULARITY_PLAN.md section 10: the number as shown is
        # converted, so an estimate reads like Apple's value of the same number; the
        # shift is not taken off first, which would cut every Apple value outside the US.
        from aso.scoring import _pop_to_searches, daily_searches

        cy = countries.get("cy")
        self.assertEqual(daily_searches(55, "cy"), _pop_to_searches(55) * cy.market)


class MatchTest(SimpleTestCase):
    def test_a_plural_s_is_the_same_word(self):
        self.assertTrue(suggestions.offers_completion("options chain", ["option chain"]))
        self.assertTrue(suggestions.offers_completion("option chain", ["options chain pro"]))
        self.assertFalse(suggestions.offers_completion("glass", ["glas"]))
        self.assertFalse(suggestions.offers_completion("kupos melt", ["kupos", "melt pizzas"]))


class CompletionTest(AskingApple, SimpleTestCase):
    def ask(self, phrase, answers, country="us"):
        with mock.patch("aso.suggestions.fetch_suggestions", side_effect=answers) as fetch:
            return suggestions.completion(phrase, country), fetch

    def test_completed(self):
        self.assertIs(self.ask("habit", [["habit tracker", "habitica"]])[0], True)

    def test_not_completed_when_the_storefront_answers_otherwise(self):
        self.assertIs(self.ask("dkjhdfkdf", [["dkny"]])[0], False)

    def test_an_empty_list_counts_only_when_the_storefront_completes_a_letter(self):
        answer, fetch = self.ask("dkjhdfkdf", [[], ["amazon", "airbnb"]])
        self.assertIs(answer, False)
        self.assertEqual(fetch.call_args_list[1].args, (suggestions.HEALTH_PREFIX, 143441))
        # Asked once a day per storefront.
        self.assertIs(self.ask("zqxw", [[]])[0], False)

    def test_a_storefront_answering_nothing_is_not_told(self):
        self.assertIsNone(self.ask("dkjhdfkdf", [[], []])[0])

    def test_a_failed_call_is_not_told(self):
        self.assertIsNone(self.ask("habit", [None])[0])

    def test_a_storefront_without_a_verified_id_is_not_asked(self):
        entry = countries.get("us")
        with mock.patch("aso.countries.get", return_value=type(entry)(**{
                **{f: getattr(entry, f) for f in entry.__dataclass_fields__}, "storefront": 0})):
            answer, fetch = self.ask("habit", [["habit"]])
        self.assertIsNone(answer)
        fetch.assert_not_called()

    def test_tests_never_ask(self):
        os.environ["RESPECTASO_NO_SUGGESTIONS"] = "1"
        answer, fetch = self.ask("habit", [["habit"]])
        self.assertIsNone(answer)
        fetch.assert_not_called()


class DayReadKeepsTheAnswerTest(TestCase):
    def test_the_days_read_carries_the_answer(self):
        itunes = mock.MagicMock()
        itunes.search_ranked.return_value = ranked_search(apps())
        with mock.patch("aso.day_reads.completion", return_value=False) as asked:
            read = day_reads.get_or_fetch("dkjhdfkdf", "us", itunes_service=itunes)
            day_reads.get_or_fetch("dkjhdfkdf", "us", itunes_service=itunes)
        self.assertIs(read.completed, False)
        self.assertEqual(asked.call_count, 1)  # once a day, with the search
        self.assertIs(KeywordDayRead.objects.get().completed, False)

    def test_not_told_leaves_it_empty(self):
        itunes = mock.MagicMock()
        itunes.search_ranked.return_value = ranked_search(apps())
        read = day_reads.get_or_fetch("habit app", "us", itunes_service=itunes)
        self.assertIsNone(read.completed)


class ResolutionTest(TestCase):
    def test_no_completion_means_no_estimate(self):
        self.assertIsNotNone(resolve_popularity(apps(), "habit app", "us", completed=None).internal)
        self.assertIsNotNone(resolve_popularity(apps(), "habit app", "us", completed=True).internal)
        pop = resolve_popularity(apps(), "habit app", "us", completed=False)
        self.assertIsNone(pop.internal)
        self.assertIsNone(pop.effective)

    def test_every_result_says_when_nobody_searches_the_keyword(self):
        from aso.column_tips import UNSEARCHED_TIP
        from aso.popularity import popularity_fields

        pop = resolve_popularity(apps(), "habit app", "us", completed=False)
        self.assertTrue(pop.unsearched)
        self.assertEqual(popularity_fields(pop)["popularity_unsearched_tip"], UNSEARCHED_TIP)
        searched = resolve_popularity(apps(), "habit app", "us", completed=True)
        self.assertEqual(popularity_fields(searched)["popularity_unsearched_tip"], "")
        with mock.patch("aso.popularity.get_popularity_source", return_value=SOURCE_APPLE), \
                mock.patch("aso.popularity._apple_value", return_value=61):
            self.assertFalse(resolve_popularity(apps(), "habit app", "us", completed=False).unsearched)

    def test_todays_read_is_used_when_not_given(self):
        itunes = mock.MagicMock()
        itunes.search_ranked.return_value = ranked_search(apps())
        with mock.patch("aso.day_reads.completion", return_value=False):
            day_reads.get_or_fetch("habit app", "us", itunes_service=itunes)
        self.assertIsNone(resolve_popularity(apps(), "habit app", "us").internal)
        self.assertIsNotNone(resolve_popularity(apps(), "habit app", "gb").internal)

    def test_apples_own_value_wins(self):
        with mock.patch("aso.popularity.get_popularity_source", return_value=SOURCE_APPLE), \
                mock.patch("aso.popularity._apple_value", return_value=61):
            pop = resolve_popularity(apps(), "habit app", "us", completed=False)
        self.assertEqual((pop.effective, pop.internal), (61, None))


class StoredRowsTest(TestCase):
    def setUp(self):
        self.app = App.objects.create(name="Mine")
        self.keyword = Keyword.objects.create(keyword="dkjhdfkdf", app=self.app)
        self.row = SearchResult.objects.create(
            keyword=self.keyword, country="us", popularity_score=30, difficulty_score=20,
            difficulty_breakdown={}, competitors_data=apps())
        scan = OpportunityScan.objects.create(keyword="dkjhdfkdf", countries=["us"])
        self.scan_row = OpportunityScanResult.objects.create(
            scan=scan, country="us", order_index=0, keyword_text="dkjhdfkdf", popularity_score=30,
            competitors_data=apps())

    def test_a_recompute_keeps_a_keyword_nobody_searches_empty(self):
        SearchResult.objects.filter(pk=self.row.pk).update(completed=False, popularity_score=None)
        recalculate_stored_popularity()
        self.assertIsNone(SearchResult.objects.get(pk=self.row.pk).popularity_score)

    def test_a_stored_row_says_when_nobody_searches_its_keyword(self):
        self.assertFalse(SearchResult.objects.get(pk=self.row.pk).popularity_resolution().unsearched)
        SearchResult.objects.filter(pk=self.row.pk).update(completed=False, popularity_score=None)
        OpportunityScanResult.objects.filter(pk=self.scan_row.pk).update(completed=False, popularity_score=None)
        self.assertTrue(SearchResult.objects.get(pk=self.row.pk).popularity_resolution().unsearched)
        self.assertTrue(OpportunityScanResult.objects.get(pk=self.scan_row.pk).popularity_resolution().unsearched)

    def test_a_keyword_nobody_searches_is_low_volume_in_the_badge_and_the_filter(self):
        SearchResult.objects.filter(pk=self.row.pk).update(completed=False, popularity_score=None)
        row = SearchResult.objects.get(pk=self.row.pk)
        row.save()
        self.assertEqual(row.targeting_advice[1], "Low Volume")
        self.assertEqual(row.classification, "Low Volume")

    def test_the_repair_asks_once_per_keyword_and_empties_every_row(self):
        with mock.patch("aso.suggestions.completion", return_value=False) as asked:
            stats = repair_stored_completions(pause=0)
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(stats, {"asked": 1, "not_completed": 1, "failed": 0})
        for model, pk in ((SearchResult, self.row.pk), (OpportunityScanResult, self.scan_row.pk)):
            row = model.objects.get(pk=pk)
            self.assertEqual((row.completed, row.popularity_score), (False, None))

    def test_the_repair_answers_todays_stored_reads_once_and_leaves_older_days(self):
        import datetime

        day_reads.store("dkjhdfkdf", "us", ranked_search(apps()))   # shares the call with the rows
        day_reads.store("zzqxv", "gb", ranked_search(apps()))       # only in today's reads
        old = day_reads.store("older", "us", ranked_search(apps()))
        KeywordDayRead.objects.filter(pk=old.pk).update(day=old.day - datetime.timedelta(days=1))
        with mock.patch("aso.suggestions.completion", return_value=False) as asked:
            stats = repair_stored_completions(pause=0)
        self.assertEqual(sorted(c.args for c in asked.call_args_list), [("dkjhdfkdf", "us"), ("zzqxv", "gb")])
        self.assertEqual(stats["not_completed"], 2)
        self.assertIs(day_reads.stored_today("dkjhdfkdf", "us").completed, False)
        self.assertIs(day_reads.stored_today("zzqxv", "gb").completed, False)
        self.assertIsNone(KeywordDayRead.objects.get(pk=old.pk).completed)

    def test_a_completed_keyword_keeps_its_estimate(self):
        with mock.patch("aso.suggestions.completion", return_value=True):
            repair_stored_completions(pause=0)
        row = SearchResult.objects.get(pk=self.row.pk)
        self.assertEqual((row.completed, row.popularity_score), (True, 30))

    def test_the_repair_is_marked_done_only_without_a_failure(self):
        storage.save_apple_settings(apple_ads={"completions_repaired": False})
        with mock.patch("aso.suggestions.completion", return_value=None), \
                mock.patch("aso.popularity.REPAIR_PAUSE", 0):
            maybe_repair_completions()
        self.assertFalse(storage.load_apple_settings()["apple_ads"]["completions_repaired"])
        with mock.patch("aso.suggestions.completion", return_value=True), \
                mock.patch("aso.popularity.REPAIR_PAUSE", 0):
            maybe_repair_completions()
        self.assertTrue(storage.load_apple_settings()["apple_ads"]["completions_repaired"])
        self.assertIs(SearchResult.objects.get(pk=self.row.pk).completed, True)


class UnsearchedCellTest(SimpleTestCase):
    def test_the_cell_says_why_on_hover_and_focus(self):
        from aso.column_tips import UNSEARCHED_TIP
        from aso.templatetags.aso_tags import unsearched_cell

        html = unsearched_cell()
        from django.utils.html import escape

        self.assertIn(f'data-tip="{escape(UNSEARCHED_TIP)}"', html)
        self.assertIn('tabindex="0"', html)
        self.assertLessEqual(len(UNSEARCHED_TIP), 75)
