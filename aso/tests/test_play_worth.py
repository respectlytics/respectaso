"""Is Google Play worth it? (aso/play_worth.py): the answer speaks of reach, from the rivals'
ratings on both stores, never of earnings, and once the reader's app is on Google Play it asks
whether more work there is worth it (owner, 2026-12-22)."""

import re

from django.test import SimpleTestCase

from aso import play_worth


def _rival(name, apple, play, installs="1M+", floor=1_000_000, found=True):
    return {"name": name, "found": found, "as_ratings": apple, "gp_ratings": play if found else None,
            "installs": installs if found else "", "installs_min": floor if found else None}


NOT_ON_PLAY = {"on_play": False, "as_ratings": 3180, "gp_ratings": None, "installs": ""}
MONEY = re.compile(r"\b(earn more|more money|revenue|profit|income|pays? off)\b", re.IGNORECASE)


class VerdictTests(SimpleTestCase):
    def _all_words(self, v):
        return " ".join([v["title"], v["lead"], v["headline"], v["word"], v["note"], *v["reasons"]])

    def test_more_people_on_google_play_is_worth_it_with_the_figures_behind_it(self):
        rows = [_rival("Drowsle", 8140, 21310, "500K+", 500_000), _rival("Hushquill", 2960, 6902, "100K+", 100_000),
                _rival("Lumenrest", 1205, None, found=False)]
        v = play_worth.verdict(short="Moonpond", own=NOT_ON_PLAY, rows=rows, checked=True)
        self.assertEqual((v["tone"], v["word"]), ("good", "Worth it"))
        self.assertEqual(v["title"], "Is Google Play worth it for Moonpond?")
        self.assertIn("2 of your 3 App Store rivals are on Google Play, the largest with 500K+ installs there.", v["reasons"])
        self.assertIn("There they have 2.5 times as many ratings as on the App Store (28,212 against 11,100).", v["reasons"])
        self.assertIn("Moonpond's 3,180 App Store ratings would be about 8,100 on Google Play.", v["reasons"][2])

    def test_fewer_or_far_fewer_people(self):
        some = play_worth.verdict(short="Moonpond", own=NOT_ON_PLAY, rows=[_rival("A", 1000, 600)], checked=True)
        low = play_worth.verdict(short="Moonpond", own=NOT_ON_PLAY, rows=[_rival("A", 1000, 200)], checked=True)
        self.assertEqual((some["tone"], low["tone"]), ("some", "low"))

    def test_nothing_to_go_on_says_so(self):
        none = play_worth.verdict(short="Moonpond", own=NOT_ON_PLAY, rows=[_rival("A", 1000, None, found=False)],
                                  checked=True)
        wait = play_worth.verdict(short="Moonpond", own=NOT_ON_PLAY, rows=[_rival("A", 1000, None, found=False)],
                                  checked=False)
        self.assertEqual((none["tone"], wait["tone"]), ("none", "wait"))

    def test_an_app_already_on_google_play_is_asked_whether_more_work_is_worth_it(self):
        rows = [_rival("Drowsle", 8140, 21310, "500K+", 500_000)]
        own = {"on_play": True, "as_ratings": 3180, "gp_ratings": 2159, "installs": "100K+"}
        v = play_worth.verdict(short="Moonpond", own=own, rows=rows, checked=True,
                               downloads={"play": 667, "total": 1209, "days": 30})
        self.assertEqual((v["tone"], v["word"]), ("some", "Worth more work"))
        self.assertEqual(v["title"], "Is more work on Google Play worth it for Moonpond?")
        self.assertIn("Moonpond has 0.7 times as many.", v["reasons"][0])
        self.assertIn("Google Play brought 55% of Moonpond's downloads in the last 30 days (667 of 1,209).", v["reasons"])
        level = play_worth.verdict(short="Moonpond", own={**own, "gp_ratings": 9000}, rows=rows, checked=True)
        self.assertEqual(level["word"], "Doing well")

    def test_the_answer_is_about_reach_never_earnings(self):
        cases = [
            play_worth.verdict(short="Moonpond", own=NOT_ON_PLAY, rows=[_rival("A", 1000, 3000)], checked=True),
            play_worth.verdict(short="Moonpond", own={"on_play": True, "as_ratings": 900, "gp_ratings": 100,
                                                      "installs": "10K+"}, rows=[_rival("A", 1000, 3000)], checked=True),
        ]
        for v in cases:
            self.assertIsNone(MONEY.search(self._all_words(v)), self._all_words(v))
            self.assertIn("not what it earns", v["note"])


class NoRatingsTest(SimpleTestCase):
    def test_an_app_with_no_app_store_ratings_says_so(self):
        rows = [{"name": "Hushly", "found": True, "as_ratings": 1000, "gp_ratings": 1500, "installs": "1M+",
                 "installs_min": 1_000_000}]
        v = play_worth.verdict(short="Moonpond", own={"on_play": True, "as_ratings": 0, "gp_ratings": 40,
                                                      "installs": "1K+"}, rows=rows, checked=True)
        self.assertEqual(v["headline"], "Moonpond has no App Store ratings yet to compare with.")

    def test_rivals_with_no_app_store_ratings_give_no_ratio(self):
        rows = [{"name": "Hushly", "found": True, "as_ratings": 0, "gp_ratings": 1500, "installs": "1M+",
                 "installs_min": 1_000_000}]
        v = play_worth.verdict(short="Moonpond", own={"on_play": False, "as_ratings": 0}, rows=rows, checked=True)
        self.assertEqual(v["tone"], "none")
        self.assertNotIn("0 App Store ratings", " ".join(v["reasons"]))
