"""Popularity source resolution - the single choke point for popularity.

RespectASO has two popularity sources:

  internal - PopularityEstimator's signal-based estimate from iTunes
             competitor data, calibrated to Apple's 1-100 scale (estimate
             v3; see ESTIMATOR_VERSION below). Works for every keyword in
             every storefront.
  apple    - Apple's official searchPopularity1to100 (observed floor ~40)
             from the Apple Ads Platform API v1 weekly top-terms dataset,
             synced into local tables by aso.apple_ads.sync.

The user picks which source powers ALL calculations (opportunity,
classification, downloads, AI tabs, MCP). Both values are stored and
displayed side by side; exactly one - the "effective" value - feeds math.

Rules enforced here (and guarded by aso_pro/tests/test_scoring_consistency.py):
  * resolve_popularity() is the ONLY caller of PopularityEstimator.estimate().
  * Resolution math itself does no network I/O - Apple values come from the
    local AppleSearchPopularity cache, materialized from the weekly
    AppleTopTerm dataset (a table read). The ONLY synchronous network path
    is the bounded first download of a never-synced country
    (sync.ensure_country_dataset). Loops that score many keywords must
    still call prefetch_apple_values() with the whole list first - it
    materializes the cache rows in one pass.
  * A keyword the App Store's search suggestions do not complete
    (aso/suggestions.py, asked once a day beside the day's search and kept
    on its KeywordDayRead) as gibberish, like "dkjhdfkdf", gets the lowest
    popularity (services.POPULARITY_FLOOR). Apple's own value for a listed
    term still wins.
  * When the Apple source is active but a keyword has no Apple value
    (absent from the dataset = not among its category's top 500 terms,
    or the country has no dataset), the internal estimate is used with
    is_fallback=True - never a missing score - capped just below the
    keyword's category floor (absent_cap). Absence is definitive for the
    active week; there is no enrichment queue.
"""

import logging
from typing import NamedTuple

from .apple_ads.storage import (  # noqa: F401 (re-exported for convenience)
    SOURCE_APPLE,
    SOURCE_INTERNAL,
    SOURCE_UNSET,
    get_popularity_source,
)
from .db_writes import rows_in_batches

logger = logging.getLogger(__name__)


class PopularityResolution(NamedTuple):
    effective: int | None   # value that feeds ALL downstream calculations
    internal: int | None    # PopularityEstimator output (raw, never capped)
    apple: int | None       # Apple searchPopularity1to100, None if no data
    source: str             # "internal" | "apple" - source of `effective`
    is_fallback: bool       # True iff apple selected but this term had no data
    genre_hint: str = ""    # Apple genre bucket inferred from competitors
    absent_ceiling: int | None = None  # cap applied on fallback (None = uncapped)
    unsearched: bool = False  # the lowest popularity because the App Store's suggestions mark the term as gibberish


def reported_by_apple(resolution) -> bool:
    """Whether the popularity every figure uses is Apple's own reported value
    (the Apple source, and the term is in Apple's dataset)."""
    return (resolution.source == "apple" and not resolution.is_fallback
            and resolution.apple is not None)


def effective_from_pair(internal, apple, source_setting, absent_ceiling=None):
    """Pure resolution of (internal, apple, setting) -> (effective, source, fallback).

    Shared by resolve_popularity() and the SearchResult model properties so
    stored rows and live scoring can never disagree.

    absent_ceiling implements the genre-aware fallback CAP (consistency
    guarantee under the Apple source): when Apple is selected and the
    term is absent from Apple's dataset, the estimate is capped just
    below the least-reported term of the keyword's own category (its
    genre floor - 1; the country's global floor - 1 when the category is
    unknown). Absence only proves "not top-500 in its category", so the
    estimate keeps its calibrated value below that bound instead of
    being compressed. Callers obtain the ceiling from
    absent_cap(country, genre); None means no dataset for the country
    (Tier A: Apple says nothing about that storefront) and the raw
    estimate is used, exactly as under the internal source.
    """
    if source_setting == SOURCE_APPLE:
        if apple is not None:
            return apple, SOURCE_APPLE, False
        if absent_ceiling and internal is not None:
            return min(internal, absent_ceiling), SOURCE_INTERNAL, True
        return internal, SOURCE_INTERNAL, True
    # Unset behaves as internal (current behavior until the user chooses).
    return internal, SOURCE_INTERNAL, False


def absent_cap(country, genre=""):
    """Fallback cap for a keyword absent from the country's dataset.

    The cap is (its category's genre floor - 1) when the category is
    known, else (the country's global floor - 1) - fully data-driven per
    country and week, recomputed at week activation (US example, week of
    2026-08-09: SPORTS floor 40 -> cap 39 ... GAMES floor 56 -> cap 55).
    None means the country has no active dataset week (Apple Ads not
    connected, or a storefront Apple does not cover, e.g. ru) - Tier A,
    where the raw estimate stands uncapped. Never raises.
    """
    try:
        from datetime import date

        from .apple_ads import storage as apple_storage
        from .models import AppleTopTerm

        active = apple_storage.load_apple_settings()["apple_ads"][
            "active_weeks"
        ].get((country or "").lower())
        if not active:
            return None
        floor = AppleTopTerm.genre_floor(
            (country or "").lower(), date.fromisoformat(active),
            genre or None,
        )
        return max(1, floor - 1) if floor else None
    except Exception as e:  # noqa: BLE001 (the cap must never break scoring)
        logger.debug("Fallback cap lookup failed: %s", e)
        return None


def make_absent_cap_lookup():
    """A memoized ``absent_cap`` for loops over many stored rows: one lookup
    per (country, genre) instead of one per row. Fresh per call, so a weekly
    dataset sync is never served from a stale memo."""
    cache: dict = {}

    def lookup(country, genre):
        key = ((country or "").lower(), genre or "")
        if key not in cache:
            cache[key] = absent_cap(*key)
        return cache[key]

    return lookup


_TODAYS_READ = object()


def guarded_estimate(internal, completed):
    """The estimate as a keyword's suggestions leave it: the lowest
    popularity (services.POPULARITY_FLOOR) when they mark it as gibberish
    (``completed`` False, suggestions.completion), as it is otherwise (True,
    or None: not asked or not told). No estimate stays no estimate."""
    from .services import POPULARITY_FLOOR

    return POPULARITY_FLOOR if completed is False and internal is not None else internal


def todays_completion(keyword, country):
    """Whether today's read of the keyword completed (KeywordDayRead), None
    when there is none or it was not told. A table read, never Apple."""
    from .local_day import local_date
    from .models import KeywordDayRead

    try:
        from django.utils import timezone

        return KeywordDayRead.objects.filter(
            term=normalize_term(keyword), country=(country or "").strip().lower(),
            day=local_date(timezone.now()),
        ).values_list("completed", flat=True).first()
    except Exception as e:  # noqa: BLE001 (the guard must never break scoring)
        logger.debug("Completion lookup failed: %s", e)
        return None


def resolve_popularity(competitors, keyword, country, apple_lookup=None, completed=_TODAYS_READ):
    """Resolve popularity for a keyword from both sources.

    Args:
        competitors: App dicts from ITunesSearchService (limit=25 canonical).
        keyword: The search keyword.
        country: Storefront country code (e.g. "us").
        apple_lookup: Optional pre-fetched {normalized_term: popularity} dict
            from AppleSearchPopularity.bulk_lookup() - pass it in loops that
            score many keywords to avoid one query per keyword.
        completed: Whether the App Store's suggestions complete the keyword
            (the day's read's ``completed``); read from today's read when
            not given.

    Returns:
        PopularityResolution.
    """
    from .apple_ads.genres import infer_genre
    from .services import PopularityEstimator

    internal = PopularityEstimator().estimate(competitors, keyword, country)
    guarded = False
    if internal is not None:
        if completed is _TODAYS_READ:
            completed = todays_completion(keyword, country)
        internal = guarded_estimate(internal, completed)
        guarded = completed is False
    apple = _apple_value(keyword, country, apple_lookup)
    source_setting = get_popularity_source()
    genre_hint = infer_genre(competitors) or ""
    ceiling = (
        absent_cap(country, genre_hint)
        if source_setting == SOURCE_APPLE else None
    )
    effective, source, is_fallback = effective_from_pair(
        internal, apple, source_setting, absent_ceiling=ceiling
    )
    return PopularityResolution(
        effective=effective,
        internal=internal,
        apple=apple,
        source=source,
        is_fallback=is_fallback,
        genre_hint=genre_hint,
        absent_ceiling=ceiling,
        unsearched=guarded and effective is not None and effective == internal,
    )


POPULARITY_PROVENANCE_KEYS = (
    "popularity_internal",
    "popularity_apple",
    "popularity_source",
    "popularity_fallback",
    "popularity_cap",
    "popularity_genre",
    "popularity_unsearched_tip",
)



def resolution_from_stored(internal, apple, country, genre="", completed=None) -> PopularityResolution:
    """Rebuild a resolution from values already on a row.

    The same PopularityResolution live scoring produces, so a stored row
    renders exactly like a fresh one. SearchResult and OpportunityScanResult
    both call this instead of each keeping a copy of the six lines.
    ``completed`` is the row's own answer from the App Store's suggestions.
    """
    source_setting = get_popularity_source()
    ceiling = (
        absent_cap(country, genre or "")
        if source_setting == SOURCE_APPLE else None
    )
    effective, source, is_fallback = effective_from_pair(
        internal, apple, source_setting, absent_ceiling=ceiling,
    )
    return PopularityResolution(
        effective=effective,
        internal=internal,
        apple=apple,
        source=source,
        is_fallback=is_fallback,
        genre_hint=genre or "",
        absent_ceiling=ceiling,
        unsearched=completed is False and internal is not None and effective == internal,
    )


def popularity_fields(resolution: PopularityResolution) -> dict:
    """Standard dual-source fields for result dicts (AI tabs, MCP, views).

    Spread into any payload whose "popularity" key carries the effective
    value, so every renderer receives both sources plus provenance, and
    whether the keyword has the lowest popularity because it reads as gibberish.
    popularity_cap/popularity_genre feed the badge popover's per-row
    explanation on fallback rows (the cap applied and the display label
    of the category it came from); both are empty on non-fallback rows.
    """
    from .apple_ads.genres import genre_label
    from .column_tips import UNSEARCHED_TIP

    return {
        # A keyword the App Store's suggestions mark as gibberish: its lowest
        # popularity shows with this on hover (popularity-display.js).
        "popularity_unsearched_tip": UNSEARCHED_TIP if resolution.unsearched else "",
        "popularity_internal": resolution.internal,
        "popularity_apple": resolution.apple,
        "popularity_source": resolution.source,
        "popularity_fallback": resolution.is_fallback,
        "popularity_cap": (
            resolution.absent_ceiling if resolution.is_fallback else None
        ),
        "popularity_genre": (
            genre_label(resolution.genre_hint)
            if resolution.is_fallback else ""
        ),
    }


def copy_popularity_fields(row: dict) -> dict:
    """Popularity value plus source provenance copied from a scored row dict.

    Use whenever a scored row is copied into a derived dict (score caches,
    coverage rows, combo reuse). A copy that keeps only "popularity" strips
    the ASA/EST provenance, so the renderer shows the value as an internal
    estimate with "no Apple data" even when it came from Apple.
    """
    row = row or {}
    return {
        "popularity": row.get("popularity", 0),
        **{k: row.get(k) for k in POPULARITY_PROVENANCE_KEYS},
    }


def prompt_source_note() -> str:
    """One-line source declaration for LLM prompts that include popularity.

    Keyword tables sent to the LLM stay effective-only (token economy); this
    single note tells the model which source produced those numbers. The ONE
    place this sentence is defined - all AI-tab prompt builders use it.
    """
    if get_popularity_source() == SOURCE_APPLE:
        return (
            "Popularity source: Apple's official search popularity (1-100) "
            "from the Apple Ads top search terms dataset (the top 500 terms "
            "per category and storefront, roughly 500+ weekly searches). "
            "Keywords NOT among Apple's top terms are scored from "
            "RespectASO's calibrated estimate, capped just below their "
            "category's least-reported Apple value, absence from the top "
            "terms bounds a keyword's popularity, it does not make the "
            "keyword or the metadata irrelevant. Apple-reported values "
            "start around 40 on this scale. Treat strong disagreement "
            "between Apple's data and the estimate as uncertainty worth "
            "flagging, never as proof either source is wrong."
        )
    return "Popularity source: RespectASO's internal estimate (5-100)."


def apple_rank_context(rows, country) -> str:
    """Compact prompt appendix: Apple dataset context for covered keywords.

    Lists only keywords present in Apple's active dataset week, with their
    genre, rank, and tier - richer signal than the bare popularity number,
    for AI analyses run under the Apple source. Returns "" when nothing is
    covered or the dataset is unavailable. Never raises.
    """
    try:
        from datetime import date

        from .apple_ads import storage as apple_storage
        from .models import AppleTopTerm

        active = apple_storage.load_apple_settings()["apple_ads"][
            "active_weeks"
        ].get((country or "").lower())
        if not active:
            return ""
        terms = sorted({
            normalize_term(row.get("keyword") or row.get("term") or "")
            for row in rows or []
            if isinstance(row, dict)
        } - {""})
        if not terms:
            return ""
        entries = AppleTopTerm.objects.filter(
            term__in=terms,
            country=(country or "").lower(),
            week=date.fromisoformat(active),
        ).order_by("genre", "rank_in_genre").values_list(
            "term", "genre", "rank_in_genre", "popularity_tier"
        )
        lines = [
            f"{term}: {genre.replace('_', ' ').title()} rank #{rank} of 500, "
            f"tier {tier}/5"
            for term, genre, rank, tier in entries[:40]
        ]
        if not lines:
            return ""
        return (
            "Apple top-search-terms context (rank within the storefront's "
            "genre, week of " + active + "): " + "; ".join(lines)
        )
    except Exception as e:  # noqa: BLE001 (prompt enrichment must never break analyses)
        logger.debug("Apple rank context skipped: %s", e)
        return ""


def refresh_rows_effective(rows, country, app=None):
    """Re-resolve stored result-row dicts under the CURRENT source setting.

    AI sessions freeze their scores at run time (correct for reports - the
    numbers must keep matching the AI's written analysis). But when a stored
    session seeds a refinement or re-simulation, its cached scores become
    inputs to a NEW run, and a run must never mix popularity sources: the
    effective value, opportunity, classification, and downloads are
    recomputed here - no network needed. Rows are copied; the stored
    session is untouched.

    Apple values prefer the local sync table over the row's snapshot: the
    table is fresher, and it covers keywords whose parent run predates the
    Apple connection. Terms Apple is still missing are queued for the next
    enrichment sync when the Apple source is active.

    ``app`` is the profile of the app the new run scores for (an
    AppProfile), and each row's own ``app_rank`` is that app's real rank, so
    a reused row is scored for the same app as a freshly scored one.

    Only keys a row already has are recomputed (row shapes vary per tab).
    The "source" key is keyword provenance (title/ai_generated/...), NOT the
    popularity source, and is never touched.
    """
    from .models import AppleSearchPopularity
    from .scoring import calc_opportunity, classify_keyword

    source_setting = get_popularity_source()
    # Dict rows carry no stored genre: the country's GLOBAL floor cap is
    # the conservative bound (DB-backed paths use the genre-aware cap).
    ceiling = (
        absent_cap(country) if source_setting == SOURCE_APPLE else None
    )
    terms = [
        normalize_term(row.get("keyword") or row.get("term") or "")
        for row in rows or []
        if isinstance(row, dict)
    ]
    prefetch_apple_values([t for t in terms if t], (country or "").lower())
    table_values = AppleSearchPopularity.bulk_lookup(
        [t for t in terms if t], (country or "").lower()
    )
    refreshed = []
    for row in rows or []:
        if not isinstance(row, dict):
            refreshed.append(row)
            continue
        new_row = dict(row)
        term = normalize_term(new_row.get("keyword") or new_row.get("term") or "")
        internal = new_row.get("popularity_internal", new_row.get("popularity"))
        if term in table_values:
            apple = table_values[term]
        else:
            apple = new_row.get("popularity_apple")
        effective, source, is_fallback = effective_from_pair(
            internal, apple, source_setting, absent_ceiling=ceiling
        )
        effective_int = effective or 0
        new_row["popularity"] = effective_int
        new_row["popularity_internal"] = internal
        new_row["popularity_apple"] = apple
        new_row["popularity_source"] = source
        new_row["popularity_fallback"] = is_fallback
        # Dict rows carry no genre, so the popover reports the global cap.
        new_row["popularity_cap"] = ceiling if is_fallback else None
        new_row["popularity_genre"] = ""
        difficulty = new_row.get("difficulty") or 0
        if "opportunity" in new_row:
            new_row["opportunity"] = calc_opportunity(
                effective_int, difficulty, country,
                app=app, app_rank=new_row.get("app_rank"), keyword=term,
            )
        if "classification" in new_row:
            new_row["classification"] = classify_keyword(
                effective_int, difficulty, country,
                app=app, app_rank=new_row.get("app_rank"), keyword=term,
            )
        if "downloads" in new_row:
            from .services import DownloadEstimator

            new_row["downloads"] = DownloadEstimator().estimate(
                effective_int, country=country
            )
        refreshed.append(new_row)
    return refreshed


def rows_source_used(rows) -> str:
    """Popularity source a stored run used, derived from its row dicts.

    Server-side mirror of formatRunSourceNote() in popularity-display.js:
    a run used Apple when any row was apple-sourced or fell back from it.
    Rows predating the dual-source fields derive to internal (accurate -
    those runs existed before the Apple source did).
    """
    for row in rows or []:
        if isinstance(row, dict) and (
            row.get("popularity_source") == SOURCE_APPLE
            or row.get("popularity_fallback")
        ):
            return SOURCE_APPLE
    return SOURCE_INTERNAL


def normalize_term(keyword: str) -> str:
    """Canonical keyword form for Apple lookups (matches sync-side storage)."""
    return (keyword or "").lower().strip()


def prefetch_apple_values(keywords, country) -> None:
    """Materialize Apple values for keywords not yet cached locally.

    Call this before any loop that scores many keywords. Since the v1
    migration this is a LOCAL operation: the weekly dataset already sits
    in AppleTopTerm, so materializing a keyword's current value is a
    table read - a term absent from the active week is definitively
    below Apple's reporting threshold and gets an explicit null row.
    The one exception is a country with no dataset at all (first use of
    a new storefront), which triggers the single bounded synchronous
    download (sync.ensure_country_dataset).

    Always safe to call: no-op when Apple is not connected, and never
    raises - any failure leaves scoring on the internal-estimate
    fallback as before.
    """
    try:
        _materialize_apple_rows(
            [normalize_term(k) for k in keywords or []], country
        )
    except Exception as e:  # noqa: BLE001 (lookup problems must never affect scoring)
        logger.debug("Apple prefetch skipped: %s", e)


def _materialize_apple_rows(terms, country) -> None:
    """Ensure an AppleSearchPopularity row exists for every given term."""
    from .apple_ads import storage as apple_storage, sync as apple_sync
    from .models import AppleSearchPopularity, AppleTopTerm

    country = (country or "").lower()
    wanted = sorted({t for t in terms if t})
    if not wanted or not country:
        return
    if not (apple_storage.apple_source_ready() and apple_storage.has_credentials()):
        return
    known = set(
        AppleSearchPopularity.objects.filter(
            term__in=wanted, country=country
        ).values_list("term", flat=True)
    )
    missing = [t for t in wanted if t not in known]
    if not missing:
        return
    active = apple_storage.load_apple_settings()["apple_ads"][
        "active_weeks"
    ].get(country)
    if not active:
        apple_sync.ensure_country_dataset(country)
        active = apple_storage.load_apple_settings()["apple_ads"][
            "active_weeks"
        ].get(country)
        if not active:
            return  # Download failed/deferred: fallback covers scoring.
    from datetime import date

    values = AppleTopTerm.values_for_week(
        missing, country, date.fromisoformat(active)
    )
    for term in missing:
        AppleSearchPopularity.objects.update_or_create(
            term=term,
            country=country,
            defaults={"popularity": values.get(term)},
        )


def _apple_value(keyword, country, apple_lookup):
    term = normalize_term(keyword)
    if not term:
        return None
    if apple_lookup is not None:
        return apple_lookup.get(term)
    from .models import AppleSearchPopularity

    values = AppleSearchPopularity.bulk_lookup([term], country)
    if term in values:
        return values[term]
    # No row yet: materialize it from the local dataset (a table read;
    # only a never-synced country costs a bounded download) so the first
    # score of a new keyword already carries the real Apple value.
    prefetch_apple_values([term], country)
    return AppleSearchPopularity.bulk_lookup([term], country).get(term)


def annotate_effective_popularity(queryset, name="effective_pop"):
    """Annotate a SearchResult queryset with the effective popularity.

    Database mirror of effective_from_pair(), INCLUDING the genre-aware
    fallback cap: with the Apple source active, rows with an Apple value
    use it, and rows without one use the internal estimate capped just
    below their inferred category's genre floor (the country's global
    floor when uninferred). Countries without a dataset (Tier A) keep
    the raw estimate. Use this for DB-level filtering/sorting so query
    results always agree with the model properties.
    """
    from django.db.models import Case, F, IntegerField, When
    from django.db.models.functions import Least

    if get_popularity_source() != SOURCE_APPLE:
        return queryset.annotate(**{name: F("popularity_score")})

    pairs = (
        queryset.values_list("country", "inferred_genre")
        .distinct().order_by()
    )
    capped_whens = []
    country_defaults = {}
    for country, genre in pairs:
        if country not in country_defaults:
            country_defaults[country] = absent_cap(country)
        if genre:
            ceiling = absent_cap(country, genre)
            if ceiling:
                capped_whens.append(When(
                    country=country, inferred_genre=genre,
                    then=Least(F("popularity_score"), ceiling),
                ))
    # Genre-specific Whens first (Case is first-match-wins), then the
    # per-country global-floor default, then Tier A raw.
    for country, ceiling in country_defaults.items():
        if ceiling:
            capped_whens.append(When(
                country=country,
                then=Least(F("popularity_score"), ceiling),
            ))
    fallback_expr = (
        Case(*capped_whens, default=F("popularity_score"),
             output_field=IntegerField())
        if capped_whens else F("popularity_score")
    )
    return queryset.annotate(**{name: Case(
        When(apple_popularity_score__isnull=False,
             then=F("apple_popularity_score")),
        default=fallback_expr,
        output_field=IntegerField(),
    )})


def recompute_all_classifications():
    """Recompute the stored classification column for every SearchResult.

    Called when the user switches popularity source (classification is a
    stored, filterable column derived from the effective popularity) and
    after a sync patches Apple values into existing rows.
    """
    from .models import SearchResult
    from .scoring import classify_keyword

    source_setting = get_popularity_source()
    updated = 0
    batch = []
    ceilings: dict[tuple, int | None] = {}
    qs = SearchResult.objects.select_related("keyword__app").only(
        "id",
        "popularity_score",
        "apple_popularity_score",
        "difficulty_score",
        "classification",
        "country",
        "inferred_genre",
        "app_rank",
        "keyword__id",
        "keyword__keyword",
        "keyword__app__id",
        "keyword__app__name",
        "keyword__app__track_id",
        "keyword__app__store_profiles",
    )
    for result in rows_in_batches(qs, 500):
        if source_setting == SOURCE_APPLE:
            key = (result.country, result.inferred_genre)
            if key not in ceilings:
                ceilings[key] = absent_cap(
                    result.country, result.inferred_genre
                )
            ceiling = ceilings[key]
        else:
            ceiling = None
        effective, _, _ = effective_from_pair(
            result.popularity_score, result.apple_popularity_score,
            source_setting, absent_ceiling=ceiling,
        )
        new_label = classify_keyword(
            effective or 0, result.difficulty_score, result.country,
            app=result.app_profile, app_rank=result.app_rank, keyword=result.keyword_text,
        )
        if new_label != result.classification:
            result.classification = new_label
            batch.append(result)
        if len(batch) >= 500:
            SearchResult.objects.bulk_update(batch, ["classification"])
            updated += len(batch)
            batch = []
    if batch:
        SearchResult.objects.bulk_update(batch, ["classification"])
        updated += len(batch)
    if updated:
        logger.info("Recomputed classification for %d results.", updated)
    return updated


# ── Estimator versioning and history recompute ──────────────────────────

# Bumped when the estimator's calibrated logic changes in a way that
# requires re-scoring stored history. Version 2 = the 2026-08 calibration
# against Apple's official dataset (see PopularityEstimator.V2_WEIGHTS).
# v3: the same weights; names are matched with accents aside (aso.words.fold,
# whole words only), and Country Opportunity Finder rows are re-scored too
# (LOCAL_LANGUAGE_POPULARITY_PLAN.md, the third study).
# v4: the same weights, placed on each storefront's own scale (services.store_shift),
# and a keyword the App Store completes nothing for keeps no estimate
# (STORE_SCALE_POPULARITY_PLAN.md, the fifth and sixth studies).
# v5: the estimate never goes below services.POPULARITY_FLOOR, a keyword the
# suggestions mark as gibberish gets exactly it instead of none, and a phrase
# they do not complete passes when each word is known (section 11); 3.3.0's
# answers are asked again under that rule (forget_old_completions).
ESTIMATOR_VERSION = 5

# Bumped when the classification RULE changes, which is separate from the
# estimator's weights: same popularity, different label. v2 taught
# classify_keyword the storefront, so a keyword with almost no searches in a
# small market is Low Volume there instead of a Sweet Spot. v3 rebuilt the
# ladder on expected downloads, which v2 only patched at the very bottom:
# "meditation" in Argentina, 6.7 searches a day, cleared the v2 floor and
# stayed a Sweet Spot while position 1 paid 0.1 to 0.4 downloads a day.
# Stored rows carry the old label until this re-runs, and the dashboard
# reads the stored label, so skipping a bump leaves the old answer on screen.
# v4: the rank is a continuous curve with downloads past #20, and a keyword
# tracked for an app is labelled for that app's ratings in the storefront.
# v5: the app is measured on the competitors' yardstick (ratings, stars,
# momentum, age: aso/strength.py), its real rank counts when it is better,
# and the rank curve is the measured one.
# v7: three decisions (High Competition became Later Target, and a keyword
# worth something today is a target today), and the real rank is final when
# the app's title already carries the keyword (KEYWORD_DECISIONS_PLAN.md).
# v8: Later Target became Worth Climbing (target it, it pays as the app
# climbs), with the same rule (KEYWORD_DECISIONS_PLAN.md, round 2).
# v9: five tags, each one range of one number on screen, demand first: Low
# Volume whenever #1 brings under a download a day, at every difficulty;
# bars at 10, 1 and 0.1 downloads a day; Hidden Gem, Avoid and Moderate
# retired, Supporting added (KEYWORD_DECISIONS_PLAN.md, round 4).
CLASSIFICATION_VERSION = 9


# Bumped when DifficultyCalculator changes in a way that should reach stored
# history. v2 removed the jumps: the weak leader cap that vanished at 1,000
# reviews, the 20% match ratio switch, the 95-to-100 steps at the top of the
# rating and velocity curves, and the small result set cap that ended at 4.
# v3: the breakdown's sentences carry no dash between words (aso/copy_rules.py);
# the scores do not move.
# v4: title matching ignores accents (aso.words.fold), so "pocasi" counts an
# app named "Počasí" (LOCAL_LANGUAGE_POPULARITY_PLAN.md).
DIFFICULTY_VERSION = 4


def recalculate_stored_difficulty() -> dict:
    """Re-score every stored difficulty from its own frozen competitors.

    Same idea as recalculate_stored_popularity(): the competitors observed at
    the time stay what they were, only the calculation changes. Covers
    Search History rows and Country Opportunity Finder rows. The download
    estimates inside each breakdown are carried over untouched, since they do
    not depend on difficulty.

    Returns {"search_results", "scan_results", "rewritten", "skipped"}.
    """
    from .models import OpportunityScanResult, SearchResult
    from .services import DifficultyCalculator

    calc = DifficultyCalculator()
    stats = {"search_results": 0, "scan_results": 0, "rewritten": 0, "skipped": 0}

    def rescore(row, keyword, field):
        competitors = row.competitors_data or []
        if not competitors:
            stats["skipped"] += 1
            return False
        score, breakdown = calc.calculate(competitors, keyword=keyword)
        old_breakdown = row.difficulty_breakdown or {}
        if "download_estimates" in old_breakdown:
            breakdown["download_estimates"] = old_breakdown["download_estimates"]
        if score == getattr(row, field) and breakdown == old_breakdown:
            return False
        setattr(row, field, score)
        row.difficulty_breakdown = breakdown
        stats["rewritten"] += 1
        return True

    batch = []
    for row in rows_in_batches(SearchResult.objects.select_related("keyword"), 200):
        stats["search_results"] += 1
        if rescore(row, row.keyword.keyword, "difficulty_score"):
            batch.append(row)
        if len(batch) >= 200:
            SearchResult.objects.bulk_update(
                batch, ["difficulty_score", "difficulty_breakdown"])
            batch = []
    if batch:
        SearchResult.objects.bulk_update(
            batch, ["difficulty_score", "difficulty_breakdown"])

    batch = []
    for row in rows_in_batches(OpportunityScanResult.objects.all(), 200):
        stats["scan_results"] += 1
        if rescore(row, row.keyword_text, "difficulty_score"):
            batch.append(row)
        if len(batch) >= 200:
            OpportunityScanResult.objects.bulk_update(
                batch, ["difficulty_score", "difficulty_breakdown"])
            batch = []
    if batch:
        OpportunityScanResult.objects.bulk_update(
            batch, ["difficulty_score", "difficulty_breakdown"])
    return stats


def maybe_upgrade_difficulty_version() -> None:
    """Re-score stored difficulty once when DIFFICULTY_VERSION bumps.

    Idempotent through its own marker. Never blocks startup: a failure
    leaves the marker so the next start retries.
    """
    from .apple_ads import storage as apple_storage

    block = apple_storage.load_apple_settings()["apple_ads"]
    if int(block.get("difficulty_version") or 1) >= DIFFICULTY_VERSION:
        return
    try:
        stats = recalculate_stored_difficulty()
        logger.info("Difficulty upgraded to v%d: %s", DIFFICULTY_VERSION, stats)
    except Exception as e:  # noqa: BLE001 (never block the app's start; retried at the next start)
        logger.error("Difficulty v%d recompute failed: %s", DIFFICULTY_VERSION, e)
        return
    apple_storage.save_apple_settings(
        apple_ads={"difficulty_version": DIFFICULTY_VERSION}
    )


def upgrade_stored_history() -> None:
    """Every one-time history upgrade, in the order they depend on each other.

    Popularity first (it feeds everything), then difficulty, then the days
    (one read per keyword and day, the reader's day, and twin rows of the
    same keyword in one storefront sharing their day's newest read), then the
    labels, which read all of it. They used to run in two threads at once, which
    could label a row from a difficulty that was about to change.
    """
    maybe_upgrade_estimator_version()
    maybe_upgrade_difficulty_version()
    tidy_history_days()
    maybe_upgrade_classification_version()
    maybe_repair_completions()


# Seconds between two keywords' calls in the one-time repair of stored rows.
REPAIR_PAUSE = 1.0


def repair_stored_completions(*, pause: float | None = None) -> dict:
    """Ask once per keyword and storefront whether the App Store completes
    the keywords stored before the guard existed (Search History and Country
    Opportunity Finder rows with ``completed`` empty, and today's stored reads,
    which a search later today reuses), and give every row of a keyword they
    mark as gibberish the lowest popularity, so history reads as a new search
    would (repair stored data at once).

    Resumable: only rows still empty are asked, and a storefront without a
    verified id answers at once without asking Apple. Returns {"asked",
    "not_completed", "failed"}; ``failed`` counts calls that could not be
    told, which the start-up upgrade retries at the next start.
    """
    import time

    from . import countries, suggestions
    from .day_reads import stored_today_unanswered
    from .models import KeywordDayRead, OpportunityScanResult, SearchResult
    from .services import POPULARITY_FLOOR

    pause = REPAIR_PAUSE if pause is None else pause
    stats = {"asked": 0, "not_completed": 0, "failed": 0}
    # (term, storefront) -> ([SearchResult ids], [OpportunityScanResult ids], [KeywordDayRead ids]):
    # rows are updated by id, so a keyword stored in another case or spacing is never missed.
    pairs: dict[tuple[str, str], tuple[list, list, list]] = {}
    for pk, keyword, country in SearchResult.objects.filter(completed__isnull=True).values_list(
            "pk", "keyword__keyword", "country"):
        pairs.setdefault((normalize_term(keyword), country), ([], [], []))[0].append(pk)
    for pk, keyword, country in OpportunityScanResult.objects.filter(completed__isnull=True).values_list(
            "pk", "keyword_text", "country"):
        pairs.setdefault((normalize_term(keyword), country), ([], [], []))[1].append(pk)
    for pk, term, country in stored_today_unanswered().values_list("pk", "term", "country"):
        pairs.setdefault((normalize_term(term), country), ([], [], []))[2].append(pk)
    for (term, country), (result_ids, scan_ids, read_ids) in pairs.items():
        entry = countries.get(country)
        if not entry or not entry.storefront:
            continue
        answer = suggestions.completion(term, country)
        stats["asked"] += 1
        if answer is None:
            stats["failed"] += 1
        else:
            for model, ids in ((SearchResult, result_ids), (OpportunityScanResult, scan_ids)):
                for start in range(0, len(ids), 500):
                    chunk = model.objects.filter(pk__in=ids[start:start + 500])
                    chunk.update(completed=answer)
                    if not answer:
                        chunk.filter(popularity_score__isnull=False).update(popularity_score=POPULARITY_FLOOR)
            for start in range(0, len(read_ids), 500):
                KeywordDayRead.objects.filter(pk__in=read_ids[start:start + 500]).update(completed=answer)
            stats["not_completed"] += answer is False
        time.sleep(pause)
    return stats


def maybe_repair_completions() -> None:
    """The guard's one-time repair of stored rows (repair_stored_completions
    above), last because it asks the App Store, about
    one keyword a second. Marked done once no call failed; a failure leaves
    the marker, and the next start asks only the rows still empty."""
    from .apple_ads import storage as apple_storage

    block = apple_storage.load_apple_settings()["apple_ads"]
    if block.get("completions_repaired"):
        return
    try:
        stats = repair_stored_completions()
    except Exception as e:  # noqa: BLE001 (never block the app's start; retried at the next start)
        logger.error("Suggestions repair failed: %s", e)
        return
    if stats["not_completed"]:
        recompute_all_classifications()
    logger.info("Suggestions repair: %s", stats)
    if not stats["failed"]:
        apple_storage.save_apple_settings(apple_ads={"completions_repaired": True})


def tidy_history_days() -> None:
    """One read per keyword, storefront and day, the reader's own day
    (keyword_scoring.keep_last_read_per_day), and twin rows of the same day
    sharing its newest read (keyword_scoring.align_twin_history). Every
    start and when the reader's time zone changes: it changes nothing once
    the days are tidy, and it mends rows an older version of the app wrote.
    Never blocks startup."""
    from .keyword_scoring import align_twin_history, keep_last_read_per_day

    try:
        removed = keep_last_read_per_day()
        changed = align_twin_history()
    except Exception as e:  # noqa: BLE001 (retried at the next start)
        logger.error("Tidying the history's days failed: %s", e)
        return
    if removed or changed:
        logger.info("History days tidied: %d earlier reads of a day removed, %d twin rows aligned.",
                    removed, changed)


def start_history_upgrade() -> None:
    """Run ``upgrade_stored_history`` on a background thread.

    DB work that must never delay startup; idempotent via the stored version
    markers. The caller starts it only once the schema is migrated, since a
    step that reads a column a pending migration adds fails until the next
    launch. Shares the scheduler's env gate so scratch and E2E servers never
    mutate seeded data.
    """
    import os
    import threading

    if os.environ.get("RESPECTASO_DISABLE_SCHEDULER") == "1":
        return
    from .apps import after_apps_ready

    threading.Thread(target=after_apps_ready(upgrade_stored_history), daemon=True, name="history-upgrade").start()


def recalculate_stored_popularity() -> dict:
    """Re-score every stored estimate with the current estimator.

    Uses each row's own frozen competitors_data snapshot and storefront, so
    history stays true to what was observed at the time - only the
    estimation FUNCTION changes. A row whose keyword the App Store's
    suggestions mark as gibberish (``completed`` False) gets the lowest popularity. Covers Search History rows and Country
    Opportunity Finder rows, which store the estimate the same way. Also
    stores the inferred genre bucket (feeds the genre-aware fallback cap)
    and recomputes classifications.

    Returns {"total", "rewritten", "skipped_no_competitors",
    "reclassified"}.
    """
    from .apple_ads.genres import infer_genre
    from .models import OpportunityScanResult, SearchResult
    from .services import PopularityEstimator

    estimator = PopularityEstimator()
    stats = {"total": 0, "rewritten": 0, "skipped_no_competitors": 0}

    def rescore(model, rows, keyword_of):
        batch = []
        for row in rows:
            stats["total"] += 1
            competitors = row.competitors_data or []
            if not competitors:
                stats["skipped_no_competitors"] += 1
                continue
            new_score = guarded_estimate(
                estimator.estimate(competitors, keyword_of(row), row.country), row.completed)
            new_genre = infer_genre(competitors) or ""
            if new_score != row.popularity_score or new_genre != row.inferred_genre:
                row.popularity_score = new_score
                row.inferred_genre = new_genre
                batch.append(row)
                stats["rewritten"] += 1
            if len(batch) >= 200:
                model.objects.bulk_update(batch, ["popularity_score", "inferred_genre"])
                batch = []
        if batch:
            model.objects.bulk_update(batch, ["popularity_score", "inferred_genre"])

    rescore(SearchResult, rows_in_batches(SearchResult.objects.all().only(
        "id", "popularity_score", "inferred_genre", "competitors_data", "country", "completed",
        "keyword__keyword",
    ).select_related("keyword"), 200), lambda row: row.keyword.keyword)
    rescore(OpportunityScanResult, rows_in_batches(OpportunityScanResult.objects.all().only(
        "id", "popularity_score", "inferred_genre", "competitors_data", "country", "keyword_text", "completed",
    ), 200), lambda row: row.keyword_text)
    reclassified = recompute_all_classifications()
    logger.info(
        "Estimator v%d recompute: %d/%d rows rewritten, %d reclassified.",
        ESTIMATOR_VERSION, stats["rewritten"], stats["total"], reclassified,
    )
    return {**stats, "reclassified": reclassified}


def maybe_upgrade_classification_version() -> None:
    """Re-classify stored history once when the classification rule changes.

    Called from AsoConfig.ready() in a background thread, like its estimator
    sibling. Idempotent: a stored marker records the applied version, and a
    failure simply leaves the marker so the next start retries.
    """
    from .apple_ads import storage as apple_storage

    block = apple_storage.load_apple_settings()["apple_ads"]
    if int(block.get("classification_version") or 1) >= CLASSIFICATION_VERSION:
        return
    try:
        # Labels read each app's profile per storefront (ratings, stars,
        # age). Seed it from what the stored searches already observed before
        # labelling, so an app that appears in its own results is labelled
        # for itself at once.
        from .app_profiles import backfill_from_history

        backfill_from_history()
        updated = recompute_all_classifications()
        logger.info(
            "Classification rule v%d applied: %s rows relabelled",
            CLASSIFICATION_VERSION, updated,
        )
    except Exception as e:  # noqa: BLE001 (never block the app's start; retried at the next start)
        logger.error(
            "Classification v%d recompute failed: %s", CLASSIFICATION_VERSION, e,
        )
        return
    apple_storage.save_apple_settings(
        apple_ads={"classification_version": CLASSIFICATION_VERSION}
    )


def forget_old_completions() -> None:
    """Empty the suggestions' answers 3.3.0 stored (its rule marked real but
    rare phrases such as "football parlay"), so the recompute gives every row
    its estimate again and maybe_repair_completions asks once more under
    today's rule (suggestions.completion). Today's reads are emptied too: a
    search later today reuses them."""
    from .apple_ads import storage as apple_storage
    from .day_reads import _today
    from .models import KeywordDayRead, OpportunityScanResult, SearchResult

    SearchResult.objects.filter(completed__isnull=False).update(completed=None)
    OpportunityScanResult.objects.filter(completed__isnull=False).update(completed=None)
    KeywordDayRead.objects.filter(day=_today(), completed__isnull=False).update(completed=None)
    apple_storage.save_apple_settings(apple_ads={"completions_repaired": False})


def maybe_upgrade_estimator_version() -> None:
    """Run the one-time history recompute when the estimator version bumps.

    Called from AsoConfig.ready() in a background thread. Idempotent:
    a stored marker in settings.json records the applied version. Fresh
    installs (no stored rows) just record the current version.
    """
    from .apple_ads import storage as apple_storage

    block = apple_storage.load_apple_settings()["apple_ads"]
    if int(block.get("est_version") or 1) >= ESTIMATOR_VERSION:
        return
    try:
        if int(block.get("est_version") or 1) < 5:
            forget_old_completions()
        stats = recalculate_stored_popularity()
        logger.info("Estimator upgraded to v%d: %s", ESTIMATOR_VERSION, stats)
    except Exception as e:  # noqa: BLE001 (never block the app's start; retried at the next start)
        logger.error("Estimator v%d recompute failed: %s", ESTIMATOR_VERSION, e)
        return
    apple_storage.save_apple_settings(
        apple_ads={"est_version": ESTIMATOR_VERSION}
    )
