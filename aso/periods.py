"""The period a store figure covers, said under its label wherever it is shown (owner, 2026-12-22:
"average rating of which time period? number of ratings over which time period? installs over
which time period? No matter under which tab, that information needs to be visible").

One word per kind of figure, from what each store says of it:
- the App Store's number of ratings and average are every rating since the app came out, unless its
  developer reset them with an update (App Store Connect Help, "Reset an app summary rating");
- Google Play's number of ratings ("received in its lifetime"), its installs and Play Console's
  lifetime average are all time; the average on the Google Play page "is weighted towards more
  recent ratings" (Play Console Help, answer 138230), so it is mostly recent.

Figures that follow a period picker (Store, Apps) take the picker's period and need no word.
aso/tests/test_figures_name_their_period.py holds every table and line to it.
"""

ALL_TIME = "all time"
MOSTLY_RECENT = "mostly recent"

# kind: (the word under the label, the tip on it or None)
PERIODS = {
    "app_store": (ALL_TIME, "Since launch, or since the developer last reset them with an update"),
    "google_play": (ALL_TIME, None),
    "both_stores": (ALL_TIME, None),
    "google_play_rating": (MOSTLY_RECENT, "Google Play weights recent ratings more"),
}
