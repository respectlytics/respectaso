"""Validate (or refit) the popularity estimator against Apple's official data.

THE ONLY sanctioned way to evaluate or retune PopularityEstimator's
calibrated weights (scoring-principles rules): it measures the shipped
estimator against ground truth from the locally synced Apple top-terms
dataset, using the estimator's own `signal_components()` - so the
features used for fitting and the features used in production are the
same code by construction.

Read-only for the product (fits are printed, never applied). Requires a
synced Apple dataset (connect Apple Ads first) and makes live iTunes
competitor fetches for the sampled terms (~1 request/second).

    manage.py apple_estimator_study [--country us] [--per-bucket 40]
                                    [--negatives 90] [--fit]

The third study (LOCAL_LANGUAGE_POPULARITY_PLAN.md, D7g) runs on a copy of
the data (DATA_DIR pointing at build/popularity_study/data):

    manage.py apple_estimator_study --local-study fetch
    manage.py apple_estimator_study --local-study judge
"""

import datetime as dt
import json
import math
import os
import random
import time
import zlib
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

BUCKETS = [(40, 45), (45, 50), (50, 55), (55, 60), (60, 65),
           (65, 70), (70, 80), (80, 101)]
NEGATIVE_SUFFIXES = ["for seniors", "with widget", "no ads", "log book",
                     "offline free", "for couples", "dark mode",
                     "for small business", "voice notes", "printable"]


class Command(BaseCommand):
    help = "Measure the popularity estimator against Apple's official values."

    def add_arguments(self, parser):
        parser.add_argument("--country", default="us")
        parser.add_argument("--per-bucket", type=int, default=40)
        parser.add_argument("--negatives", type=int, default=90)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--fit", action="store_true",
                            help="Also fit and print candidate weights "
                                 "(never applied automatically).")
        parser.add_argument("--cache", default="",
                            help="JSON file of the measured terms and their raw "
                                 "competitors; reused if present, so a refit never refetches.")
        parser.add_argument("--local-study", choices=("fetch", "judge"), default="",
                            help="The third study (D7g): fetch its samples, or judge its candidates.")
        parser.add_argument("--scale-study", choices=("fetch", "judge"), default="",
                            help="the fourth study (STORE_SCALE_POPULARITY_PLAN.md)")
        parser.add_argument("--floor-study", choices=("fetch", "judge"), default="",
                            help="the fifth study (STORE_SCALE_POPULARITY_PLAN.md section 6)")
        parser.add_argument("--guard-study", choices=("fetch", "repeat", "judge"), default="",
                            help="the sixth study (STORE_SCALE_POPULARITY_PLAN.md section 8)")
        parser.add_argument("--seen-dirs", default="build/popularity_study,build/popularity_study2,build/popularity_study3",
                            help="every earlier study's cache: the sixth study samples none of their terms")
        parser.add_argument("--seen-dir", default="build/popularity_study2",
                            help="the fourth study's cache, seen data for the fifth study")
        parser.add_argument("--train-dir", default="build/popularity_study",
                            help="the third study's cache, the fourth study's training data")
        parser.add_argument("--study-dir", default="build/popularity_study",
                            help="Where the third study keeps its caches.")
        parser.add_argument("--judge", default="",
                            help="country=cache.json pairs, comma separated: judge the "
                                 "second study's candidates (plan D7d) on those cached "
                                 "samples together, without fetching anything.")

    def handle(self, *args, **options):
        import django.apps  # noqa: F401 (ensure app registry ready)

        if options["guard_study"]:
            folder = Path(options["study_dir"])
            if options["guard_study"] == "fetch":
                fetch_guard_study(folder, [Path(p) for p in options["seen_dirs"].split(",") if p],
                                  options["seed"], self.stdout.write)
            elif options["guard_study"] == "repeat":
                repeat_guard_study(folder, self.stdout.write)
            else:
                judge_guard_study(folder, self.stdout.write)
            return
        if options["floor_study"]:
            folder, train, seen = Path(options["study_dir"]), Path(options["train_dir"]), Path(options["seen_dir"])
            if options["floor_study"] == "fetch":
                fetch_floor_study(folder, train, options["seed"], self.stdout.write)
            else:
                judge_floor_study(folder, train, seen, self.stdout.write)
            return
        if options["scale_study"]:
            folder, train = Path(options["study_dir"]), Path(options["train_dir"])
            if options["scale_study"] == "fetch":
                fetch_scale_study(folder, train, options["seed"], self.stdout.write)
            else:
                judge_scale_study(folder, train, options["seed"], self.stdout.write)
            return
        if options["local_study"]:
            folder = Path(options["study_dir"])
            if options["local_study"] == "fetch":
                fetch_local_study(folder, options["seed"], self.stdout.write)
            else:
                judge_local_study(folder, options["seed"], self.stdout.write)
            return

        if options["judge"]:
            pairs = [item.split("=", 1) for item in options["judge"].split(",") if item.strip()]
            judge_second_study({c.strip().lower(): path.strip() for c, path in pairs},
                               options["seed"], self.stdout.write)
            return

        from aso.apple_ads import storage
        from aso.models import AppleTopTerm
        from aso.services import (
            ITunesRateLimited,
            ITunesSearchService,
            PopularityEstimator,
            SearchAPIUnavailableError,
        )

        random.seed(options["seed"])
        country = options["country"].lower()
        active = storage.load_apple_settings()["apple_ads"][
            "active_weeks"
        ].get(country)
        if not active:
            raise CommandError(
                f"No synced Apple dataset for '{country}'. Connect Apple "
                "Ads and let the weekly sync run first."
            )
        week = dt.date.fromisoformat(active)

        rows = list(
            AppleTopTerm.objects.filter(country=country, week=week)
            .values("term", "popularity")
        )
        best = {}
        for row in rows:
            if (row["term"] not in best
                    or row["popularity"] > best[row["term"]]["popularity"]):
                best[row["term"]] = row
        dataset_terms = set(best)
        sample = []
        for lo, hi in BUCKETS:
            bucket = [r for r in best.values() if lo <= r["popularity"] < hi]
            random.shuffle(bucket)
            sample.extend(bucket[:options["per_bucket"]])

        negatives = []
        short_terms = [t for t in dataset_terms if len(t.split()) <= 2]
        random.shuffle(short_terms)
        for term in short_terms:
            for suffix in NEGATIVE_SUFFIXES:
                candidate = f"{term} {suffix}"
                if candidate not in dataset_terms:
                    negatives.append(candidate)
                    break
            if len(negatives) >= options["negatives"]:
                break

        self.stdout.write(
            f"Sampling {len(sample)} head terms + {len(negatives)} "
            f"below-top-terms negatives ({country}, week of {week})..."
        )

        estimator = PopularityEstimator()
        cache = options.get("cache")
        if cache and os.path.exists(cache):
            raw = json.loads(Path(cache).read_text())
            self.stdout.write(f"Using {len(raw)} cached terms from {cache}")
        else:
            itunes = ITunesSearchService()
            # A partial cache from an interrupted run is resumed, not refetched.
            partial = f"{cache}.partial" if cache else ""
            raw = json.loads(Path(partial).read_text()) if partial and os.path.exists(partial) else []
            done = {item["term"] for item in raw}
            work = ([(r["term"], r["popularity"]) for r in sample]
                    + [(t, None) for t in negatives])
            random.shuffle(work)
            for index, (term, label) in enumerate(work):
                if term in done:
                    continue
                competitors = None
                for attempt in range(4):
                    try:
                        competitors = itunes.search_ranked(term, country=country).apps
                        break
                    except (SearchAPIUnavailableError, ITunesRateLimited):
                        # Apple throttles bursts; back off and try again.
                        time.sleep(30 * (attempt + 1))
                if not competitors:
                    continue
                raw.append({"term": term, "apple": label, "competitors": competitors})
                if index and index % 25 == 0:
                    self.stdout.write(f"  ...{index}/{len(work)}")
                    if partial:
                        Path(partial).write_text(json.dumps(raw))
                time.sleep(1.6)
            if cache:
                Path(cache).write_text(json.dumps(raw))
                if os.path.exists(partial):
                    os.remove(partial)
        measured = []
        for item in raw:
            components = estimator.signal_components(item["competitors"], item["term"], country)
            measured.append({
                "country": country, "term": item["term"], "apple": item["apple"],
                "competitors": item["competitors"],
                "est": estimator.estimate(item["competitors"], item["term"], country),
                **components,
            })

        head = [m for m in measured if m["apple"] is not None]
        tail = [m for m in measured if m["apple"] is None]
        if len(head) < 30:
            raise CommandError("Too few head samples measured, aborting.")

        est_values = [m["est"] for m in head]
        apple_values = [m["apple"] for m in head]
        tail_est = [m["est"] for m in tail]
        self.stdout.write(self.style.MIGRATE_HEADING("\n== Shipped estimator vs Apple =="))
        self.stdout.write(
            f"  head n={len(head)}: pearson={_pearson(est_values, apple_values):.3f} "
            f"spearman={_spearman(est_values, apple_values):.3f} "
            f"mae={sum(abs(e - a) for e, a in zip(est_values, apple_values)) / len(head):.2f}"
        )
        if tail_est:
            self.stdout.write(
                f"  tail n={len(tail_est)}: mean={sum(tail_est) / len(tail_est):.1f} "
                f">40: {sum(v > 40 for v in tail_est)} "
                f">60: {sum(v > 60 for v in tail_est)}"
            )
        self.stdout.write(
            f"  head-vs-tail AUC: {_auc(est_values, tail_est):.3f}"
        )

        if options["fit"]:
            judge_candidates(measured, estimator, options["seed"], self.stdout.write)
            feature_names = [k for k in estimator.V2_WEIGHTS if k != "intercept"]
            X = [[1.0] + [m[f] for f in feature_names] for m in head]
            weights = _ridge_fit(X, apple_values)
            self.stdout.write(self.style.MIGRATE_HEADING("\n== Candidate refit (NOT applied) =="))
            self.stdout.write(json.dumps(
                {"intercept": round(weights[0], 4), **{
                    f: round(w, 4) for f, w in zip(feature_names, weights[1:])
                }}, indent=1))
            self.stdout.write(
                "  To ship a refit: update PopularityEstimator.V2_WEIGHTS, "
                "bump aso.popularity.ESTIMATOR_VERSION, rerun this command "
                "as validation, and update the methodology pages."
            )


HELD_OUT_SHARE = 0.30
SHIPPED_TOLERANCE = 0.02
MAX_FLIP = 6.0
MAX_SWAP = 6.0
CANDIDATES = {
    # D7 of STRENGTH_AND_RANK_CALIBRATION_PLAN.md: x_top1_exact (the ratings
    # of the strongest top-five exact match) is replaced by the smooth share.
    "A": ["f_result", "f_leader", "f_title", "f_depth", "f_spec", "f_exact",
          "x_exact_share", "x_leader_mag"],
    "B": ["f_result", "f_leader", "f_title", "f_depth", "f_spec", "f_exact",
          "x_exact_share", "x_leader_mag", "x_exact_brand"],
    # Registered 2026-09-22, before the estimator data was fetched: the same
    # two with the leader found through a smooth gate instead of a cut at the
    # middle of the results, where one app moving one place removed it.
    "C": ["f_result", "f_leader_smooth", "f_title", "f_depth", "f_spec", "f_exact",
          "x_exact_share", "x_leader_mag_smooth"],
    "D": ["f_result", "f_leader_smooth", "f_title", "f_depth", "f_spec", "f_exact",
          "x_exact_share", "x_leader_mag_smooth", "x_exact_brand_smooth"],
}

# Registered 2026-09-23 (plan, D7b), after A to D failed P2 and P3: keep the
# shipped fit and replace only what jumps. Each maps a shipped signal to its
# replacement; the replacements under "free" are fitted with the intercept,
# every other weight stays at its shipped value.
PARTIAL_CANDIDATES = {
    "E": {"replace": {"x_top1_exact": "x_exact_mag"}, "free": ["x_exact_mag"]},
    "F": {"replace": {"x_top1_exact": "x_exact_mag", "f_leader": "f_leader_smooth",
                      "x_leader_mag": "x_leader_mag_smooth"},
          "free": ["x_exact_mag"]},
}


def _partial_fit(shipped, spec, train):
    """The shipped weights with the replacements in place; only the intercept
    and the free signals fitted, on what the frozen weights leave over."""
    frozen = {spec["replace"].get(name, name): w for name, w in shipped.items()
              if name != "intercept" and spec["replace"].get(name, name) not in spec["free"]}
    residual = [m["apple"] - sum(w * m[name] for name, w in frozen.items()) for m in train]
    fitted = _ridge_fit([[1.0] + [m[f] for f in spec["free"]] for m in train], residual)
    return {"intercept": fitted[0], **frozen, **dict(zip(spec["free"], fitted[1:]))}


# The second study (plan D7d), registered before its data was read.
SECOND_STUDY_CANDIDATES = {
    "S": ["f_result", "f_leader", "f_title", "f_depth", "f_spec", "f_exact",
          "x_top1_exact", "x_leader_mag"],
    "G": ["f_result", "f_leader_smooth", "f_title", "f_depth", "f_spec", "f_exact",
          "x_exact_mag", "x_leader_mag_smooth"],
    "H": ["f_result", "f_leader_smooth", "f_title", "f_depth", "f_spec", "f_exact",
          "x_exact_mag", "x_leader_mag_smooth", "x_exact_share"],
}
CENSORED_FIT_ROUNDS = 50


def _week_floors(countries):
    """The lowest popularity Apple reported in each storefront's active week:
    an unreported term sits below it."""
    from django.db.models import Min

    from aso.apple_ads import storage
    from aso.models import AppleTopTerm

    weeks = storage.load_apple_settings()["apple_ads"]["active_weeks"]
    floors = {}
    for country in countries:
        week = dt.date.fromisoformat(weeks[country])
        floors[country] = AppleTopTerm.objects.filter(
            country=country, week=week,
        ).aggregate(low=Min("popularity"))["low"]
    return floors


def _censored_fit(features, heads, negatives, floors):
    """Ridge on the head terms, plus each negative that the fit puts above
    its storefront's floor, targeted at that floor; repeated until the set
    of such negatives stops changing (plan D7d)."""
    active = set()
    weights = None
    for _ in range(CENSORED_FIT_ROUNDS):
        rows = heads + [n for i, n in enumerate(negatives) if i in active]
        targets = [m["apple"] for m in heads] + [
            floors[n["country"]] for i, n in enumerate(negatives) if i in active
        ]
        fitted = _ridge_fit([[1.0] + [m[f] for f in features] for m in rows], targets)
        weights = {"intercept": fitted[0], **dict(zip(features, fitted[1:]))}
        above = {
            i for i, n in enumerate(negatives)
            if _estimate_with(weights, n) > floors[n["country"]]
        }
        if above == active:
            break
        active = above
    return weights


def judge_second_study(caches, seed, write):
    """Fit S, G and H on the training terms of every storefront together and
    judge them against the shipped estimator on the held-out terms, by the
    gates P1 to P4 (plan D7d)."""
    from aso.services import PopularityEstimator

    estimator = PopularityEstimator()
    floors = _week_floors(list(caches))
    measured = []
    for country, path in caches.items():
        for item in json.loads(Path(path).read_text()):
            components = estimator.signal_components(item["competitors"], item["term"], country)
            if components is None:
                continue
            measured.append({"country": country, "term": item["term"], "apple": item["apple"],
                             "competitors": item["competitors"], **components})

    def held_out(m):
        key = f"{seed}:{m['country']}:{m['term']}"
        return (zlib.crc32(key.encode()) % 1000) / 1000 < HELD_OUT_SHARE

    train = [m for m in measured if not held_out(m)]
    test = [m for m in measured if held_out(m)]
    train_heads = [m for m in train if m["apple"] is not None]
    train_negatives = [m for m in train if m["apple"] is None]
    test_heads = [m for m in test if m["apple"] is not None]
    test_negatives = [m for m in test if m["apple"] is None]

    models = {"shipped": dict(estimator.V2_WEIGHTS)}
    for name, features in SECOND_STUDY_CANDIDATES.items():
        models[name] = _censored_fit(features, train_heads, train_negatives, floors)

    write(f"\n== Second study (D7d): {len(caches)} storefronts, floors {floors} ==")
    write(f"  train {len(train_heads)} head terms and {len(train_negatives)} negatives; "
          f"held out {len(test_heads)} and {len(test_negatives)}")
    results = {}
    for name, weights in models.items():
        head_est = [_estimate_with(weights, m) for m in test_heads]
        tail_est = [_estimate_with(weights, m) for m in test_negatives]
        results[name] = {
            "spearman": _spearman(head_est, [m["apple"] for m in test_heads]),
            "auc": _auc(head_est, tail_est),
            "flip": _largest_flip(weights, test, estimator),
            "swap": _largest_swap(weights, test, estimator),
            "negatives_high": sum(
                _estimate_with(weights, m) > floors[m["country"]] for m in test_negatives
            ),
            "per_country": {
                c: _spearman([_estimate_with(weights, m) for m in test_heads if m["country"] == c],
                             [m["apple"] for m in test_heads if m["country"] == c])
                for c in caches
            },
            "weights": weights,
        }
    base = results["shipped"]
    for name, r in results.items():
        line = (f"  {name:8} spearman={r['spearman']:.3f} auc={r['auc']:.3f} "
                f"largest title flip={r['flip']} largest neighbour swap={r['swap']} "
                f"negatives above their floor={r['negatives_high']}/{len(test_negatives)}")
        if name != "shipped":
            p1 = r["spearman"] >= base["spearman"] - SHIPPED_TOLERANCE
            p2 = r["auc"] >= base["auc"] - SHIPPED_TOLERANCE
            p3 = r["flip"] <= MAX_FLIP
            p4 = r["swap"] <= MAX_SWAP
            r["passes"] = p1 and p2 and p3 and p4
            line += (f"  P1 {'PASS' if p1 else 'FAIL'}  P2 {'PASS' if p2 else 'FAIL'}"
                     f"  P3 {'PASS' if p3 else 'FAIL'}  P4 {'PASS' if p4 else 'FAIL'}")
        write(line)
        write("           per storefront: " + ", ".join(
            f"{c} {v:.3f}" for c, v in r["per_country"].items()))
    passing = [n for n in SECOND_STUDY_CANDIDATES if results[n].get("passes")]
    if passing:
        winner = max(passing, key=lambda n: results[n]["spearman"])
        write(f"\n  Ships: candidate {winner}")
        write(json.dumps({k: round(v, 4) for k, v in results[winner]["weights"].items()}, indent=1))
    else:
        write("\n  No candidate passes all four gates: the shipped estimator stays.")
    return results


def _estimate_with(weights, components):
    raw = weights["intercept"] + sum(
        w * components[name] for name, w in weights.items() if name != "intercept"
    )
    return round(max(1, min(100, raw)))


def _flip_title(competitor, keyword):
    """The same app with its title's match to the keyword switched."""
    from aso.services import _keyword_title_evidence

    flipped = dict(competitor)
    evidence = _keyword_title_evidence(
        keyword.lower(), competitor.get("trackName", ""), competitor.get("primaryGenreName", ""),
    )
    if evidence["exact_phrase"] or evidence["all_words"] or evidence["evidence"] > 0:
        flipped["trackName"] = "Qzx Utility"
    else:
        flipped["trackName"] = keyword.title()
    return flipped


def _largest_flip(weights, items, estimator):
    """The most any single app's title can move the estimate, over the
    given terms and each one's top ten apps."""
    worst = 0
    for item in items:
        base = _estimate_with(weights, estimator.signal_components(item["competitors"], item["term"], item["country"]))
        for index in range(min(10, len(item["competitors"]))):
            competitors = list(item["competitors"])
            competitors[index] = _flip_title(competitors[index], item["term"])
            moved = _estimate_with(weights, estimator.signal_components(competitors, item["term"], item["country"]))
            worst = max(worst, abs(moved - base))
    return worst


def _largest_swap(weights, items, estimator):
    """The most swapping two neighbouring apps can move the estimate, over
    the given terms and their whole result lists: one app moving one place."""
    worst = 0
    for item in items:
        base = _estimate_with(weights, estimator.signal_components(item["competitors"], item["term"], item["country"]))
        for index in range(len(item["competitors"]) - 1):
            competitors = list(item["competitors"])
            competitors[index], competitors[index + 1] = competitors[index + 1], competitors[index]
            moved = _estimate_with(weights, estimator.signal_components(competitors, item["term"], item["country"]))
            worst = max(worst, abs(moved - base))
    return worst


def judge_candidates(measured, estimator, seed, write):
    """Fit the candidates on the training terms and judge them against the
    shipped estimator on the held-out terms, by the pre-registered gates:

        P1  Spearman at least the shipped value minus 0.02
        P2  head-versus-tail AUC at least the shipped value minus 0.02
        P3  one app's title match flipped moves the estimate at most 6
        P4  two neighbouring apps swapped move the estimate at most 6
    """
    def held_out(term):
        return (zlib.crc32(f"{seed}:{term}".encode()) % 1000) / 1000 < HELD_OUT_SHARE

    head = [m for m in measured if m["apple"] is not None]
    tail = [m for m in measured if m["apple"] is None]
    train = [m for m in head if not held_out(m["term"])]
    test = [m for m in head if held_out(m["term"])]
    test_tail = [m for m in tail if held_out(m["term"])]
    apple = [m["apple"] for m in test]

    shipped = dict(estimator.V2_WEIGHTS)
    models = {"shipped": shipped}
    for name, features in CANDIDATES.items():
        X = [[1.0] + [m[f] for f in features] for m in train]
        fitted = _ridge_fit(X, [m["apple"] for m in train])
        models[name] = {"intercept": fitted[0], **dict(zip(features, fitted[1:]))}
    for name, spec in PARTIAL_CANDIDATES.items():
        models[name] = _partial_fit(shipped, spec, train)

    results = {}
    for name, weights in models.items():
        head_est = [_estimate_with(weights, m) for m in test]
        tail_est = [_estimate_with(weights, m) for m in test_tail]
        results[name] = {
            "spearman": _spearman(head_est, apple),
            "auc": _auc(head_est, tail_est),
            "flip": _largest_flip(weights, test + test_tail, estimator),
            "swap": _largest_swap(weights, test + test_tail, estimator),
            "weights": weights,
        }
    write(f"\n== Candidates on {len(test)} held-out head terms, {len(test_tail)} held-out negatives ==")
    base = results["shipped"]
    for name, r in results.items():
        negatives_high = sum(_estimate_with(r["weights"], m) > 40 for m in test_tail)
        line = (f"  {name:8} spearman={r['spearman']:.3f} auc={r['auc']:.3f} "
                f"largest title flip={r['flip']} largest neighbour swap={r['swap']} "
                f"negatives above 40={negatives_high}")
        if name != "shipped":
            p1 = r["spearman"] >= base["spearman"] - SHIPPED_TOLERANCE
            p2 = r["auc"] >= base["auc"] - SHIPPED_TOLERANCE
            p3 = r["flip"] <= MAX_FLIP
            p4 = r["swap"] <= MAX_SWAP
            r["passes"] = p1 and p2 and p3 and p4
            line += (f"  P1 {'PASS' if p1 else 'FAIL'}  P2 {'PASS' if p2 else 'FAIL'}"
                     f"  P3 {'PASS' if p3 else 'FAIL'}  P4 {'PASS' if p4 else 'FAIL'}")
        write(line)
    passing = [n for n in [*CANDIDATES, *PARTIAL_CANDIDATES] if results[n].get("passes")]
    if passing:
        winner = max(passing, key=lambda n: results[n]["spearman"])
        write(f"\n  Ships: candidate {winner}")
        write(json.dumps({k: round(v, 4) for k, v in results[winner]["weights"].items()}, indent=1))
    else:
        write("\n  No candidate passes all four gates: the shipped estimator stays.")
    return results


def _pearson(a, b):
    n = len(a)
    mean_a, mean_b = sum(a) / n, sum(b) / n
    cov = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    var_a = math.sqrt(sum((x - mean_a) ** 2 for x in a))
    var_b = math.sqrt(sum((y - mean_b) ** 2 for y in b))
    return cov / (var_a * var_b) if var_a and var_b else 0.0


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def _spearman(a, b):
    return _pearson(_ranks(a), _ranks(b))


def _auc(head_scores, tail_scores):
    if not head_scores or not tail_scores:
        return 0.0
    wins = ties = 0
    for h in head_scores:
        for t in tail_scores:
            if h > t:
                wins += 1
            elif h == t:
                ties += 1
    return (wins + ties / 2) / (len(head_scores) * len(tail_scores))


def _ridge_fit(X, y, lam=1.0):
    n = len(X[0])
    XtX = [[sum(r[i] * r[j] for r in X) for j in range(n)] for i in range(n)]
    for i in range(n):
        XtX[i][i] += lam
    Xty = [sum(r[i] * yi for r, yi in zip(X, y)) for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(XtX[r][col]))
        XtX[col], XtX[pivot] = XtX[pivot], XtX[col]
        Xty[col], Xty[pivot] = Xty[pivot], Xty[col]
        div = XtX[col][col] or 1e-9
        XtX[col] = [v / div for v in XtX[col]]
        Xty[col] /= div
        for row in range(n):
            if row != col and XtX[row][col]:
                factor = XtX[row][col]
                XtX[row] = [a - factor * b for a, b in zip(XtX[row], XtX[col])]
                Xty[row] -= factor * Xty[col]
    return Xty


# --------------------------------------------------------------------------- #
# The third study (LOCAL_LANGUAGE_POPULARITY_PLAN.md, section 2c, D7g),
# registered before its data was fetched.
# --------------------------------------------------------------------------- #

LOCAL_TARGETS = ("gr", "cz", "hu", "pt", "pl", "ro", "tr", "ua", "sa", "th")
LOCAL_GUARDS = ("us", "de", "jp")
LOCAL_PER_BUCKET = 4          # local head terms per popularity bucket
OTHER_PER_BUCKET = 4          # other head terms per popularity bucket
SUFFIX_NEGATIVES = 8
LOCAL_NEGATIVES = 8
LOCAL_SHARE = 0.5             # a term is local when more than half its words are not US words
FETCH_ATTEMPTS = 4


def us_vocabulary() -> set:
    """Every word of every US top term in the database, over all its weeks."""
    from aso.models import AppleTopTerm
    from aso.words import tokenize_words

    words = set()
    for term in AppleTopTerm.objects.filter(country="us").values_list("term", flat=True).distinct():
        words.update(tokenize_words(term))
    return words


def is_local_term(term: str, vocabulary: set) -> bool:
    """Most of the term's words (digits aside) never occur in a US top term."""
    from aso.words import tokenize_words

    words = tokenize_words(term, letters_only=True)
    return bool(words) and sum(w not in vocabulary for w in words) / len(words) > LOCAL_SHARE


def local_study_sample(country: str, rows: list[dict], vocabulary: set, excluded: set, seed: int) -> list[dict]:
    """The registered sample of one storefront: per popularity bucket 4 local
    and 4 other head terms (each group filled from the other when short),
    8 suffix negatives and 8 local negatives, none of them in ``excluded``."""
    rng = random.Random(f"{seed}:{country}")
    best = {}
    for row in rows:
        if row["term"] not in best or row["popularity"] > best[row["term"]]:
            best[row["term"]] = row["popularity"]
    dataset = set(best)
    pool = sorted(t for t in best if (country, t) not in excluded)
    local = {t for t in pool if is_local_term(t, vocabulary)}
    sample = []
    for lo, hi in BUCKETS:
        bucket = [t for t in pool if lo <= best[t] < hi]
        rng.shuffle(bucket)
        locals_ = [t for t in bucket if t in local]
        others = [t for t in bucket if t not in local]
        take_local = min(LOCAL_PER_BUCKET + max(0, OTHER_PER_BUCKET - len(others)), len(locals_))
        take_other = min(OTHER_PER_BUCKET + LOCAL_PER_BUCKET - take_local, len(others))
        for term in locals_[:take_local] + others[:take_other]:
            sample.append({"term": term, "apple": best[term], "local": term in local, "kind": "head"})
    short = [t for t in pool if len(t.split()) <= 2]
    rng.shuffle(short)
    negatives = []
    for term in short:
        for suffix in NEGATIVE_SUFFIXES:
            candidate = f"{term} {suffix}"
            if candidate not in dataset:
                negatives.append({"term": candidate, "apple": None, "local": False, "kind": "neg_suffix"})
                break
        if len(negatives) >= SUFFIX_NEGATIVES:
            break
    local_pool = sorted(local)
    rng.shuffle(local_pool)
    for index, term in enumerate(local_pool):
        other = local_pool[(index + 1) % len(local_pool)]
        candidate = f"{term} {other.split()[0]}"
        if candidate not in dataset and other != term:
            negatives.append({"term": candidate, "apple": None, "local": True, "kind": "neg_local"})
        if sum(n["kind"] == "neg_local" for n in negatives) >= LOCAL_NEGATIVES:
            break
    return sample + negatives


def _excluded_terms(folder: Path) -> set:
    """(country, term) of the 2026-12-03 measurements (plan section 1)."""
    excluded = set()
    first = folder / "out.json"
    if first.exists():
        excluded |= {("gr", item["term"]) for item in json.loads(first.read_text())}
    pilot = folder / "pilot.log"
    if pilot.exists():
        for line in pilot.read_text().splitlines():
            if line.startswith('{"cc"'):
                item = json.loads(line)
                excluded.add((item["cc"], item["term"]))
    return excluded


def _write_atomic(path: Path, data) -> None:
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


def fetch_local_study(folder: Path, seed: int, write, *, itunes=None, limiter=None) -> None:
    """Fetch every store's sample into ``folder/<country>.json``, resuming
    what an earlier run left; paced by the shared App Store limiter."""
    from aso.apple_ads import storage
    from aso.models import AppleTopTerm
    from aso.services import ITunesSearchService
    from aso.throttle import AdaptiveITunesRateLimiter

    folder.mkdir(parents=True, exist_ok=True)
    itunes = itunes or ITunesSearchService()
    limiter = limiter or AdaptiveITunesRateLimiter()
    weeks = storage.load_apple_settings()["apple_ads"]["active_weeks"]
    vocabulary = us_vocabulary()
    excluded = _excluded_terms(folder)
    for country in LOCAL_TARGETS + LOCAL_GUARDS:
        week = weeks.get(country)
        if not week:
            raise CommandError(f"No active Apple week for '{country}'.")
        rows = list(AppleTopTerm.objects.filter(country=country, week=dt.date.fromisoformat(week))
                    .values("term", "popularity"))
        sample = local_study_sample(country, rows, vocabulary, excluded, seed)
        _fetch_sample(folder / f"{country}.json", country, week, sample, write, itunes, limiter)


def _fetch_sample(cache: Path, country: str, week: str, sample: list[dict], write, itunes, limiter) -> None:
    """Search every term of ``sample`` in ``country`` into ``cache``,
    resuming what an earlier run left; paced by the shared App Store limiter."""
    from requests import RequestException

    from aso.services import ITunesRateLimited, SearchAPIUnavailableError

    done = json.loads(cache.read_text()) if cache.exists() else []
    have = {item["term"] for item in done}
    write(f"{cache.stem} (week of {week}): {len(sample)} terms, {len(have)} already fetched")
    for index, item in enumerate(sample):
        if item["term"] in have:
            continue
        competitors = None
        for _attempt in range(FETCH_ATTEMPTS):
            limiter.wait()
            try:
                competitors = itunes.search_ranked(item["term"], country=country).apps
                limiter.record_success()
                break
            except ITunesRateLimited as exc:
                limiter.record_failure(retry_after=getattr(exc, "retry_after", None))
            except (RequestException, SearchAPIUnavailableError):
                limiter.record_failure()
        if competitors is None:
            write(f"  gave up on {item['term']!r}")
            continue
        done.append({**item, "country": country, "week": week, "competitors": competitors})
        if index % 10 == 0:
            _write_atomic(cache, done)
    _write_atomic(cache, done)
    write(f"  {cache.stem}: {len(done)} of {len(sample)} fetched")


LOCAL_CANDIDATES = {
    # name: (folded, the weights fitted on top of the shipped ones)
    "F": (True, []),
    "L1": (True, ["x_store_gap"]),
    "L2": (True, ["x_store_gap", "x_store_gap_mag"]),
    "L1n": (False, ["x_store_gap"]),
    "L2n": (False, ["x_store_gap", "x_store_gap_mag"]),
}
Q1_GAIN = 2.0          # pooled local error at least this much lower
Q1_STORE_SLACK = 1.0   # no store's local error higher by more than this
GUARD_SLACK = 0.5      # Q6 and Q7: error at most this much higher
US_MAX_MOVE = 2        # Q5
US_DIFFICULTY_MOVE = 1  # folding: no US difficulty moves more than this


def _unfolded(text):
    """Title matching before LOCAL_LANGUAGE_POPULARITY_PLAN.md: case aside only."""
    return (text or "").lower()


def _without_folding():
    """Title matching exactly as the shipped estimator was fitted with it:
    fold off in services (tokens) and in words (has_phrase)."""
    import contextlib
    from unittest import mock

    stack = contextlib.ExitStack()
    stack.enter_context(mock.patch("aso.services.fold", _unfolded))
    stack.enter_context(mock.patch("aso.words.fold", _unfolded))
    return stack


def _components(estimator, item, folded):
    """signal_components of one cached term, with folding on or off (off
    gives exactly the matching the shipped estimator was fitted with)."""

    if folded:
        return estimator.signal_components(item["competitors"], item["term"], item["country"])
    with _without_folding():
        return estimator.signal_components(item["competitors"], item["term"], item["country"])


def _raw_with(weights, components):
    return weights["intercept"] + sum(w * components[n] for n, w in weights.items() if n != "intercept")


def _partial_censored_fit(base, free, heads, negatives, floors):
    """The shipped weights frozen, intercept included; only ``free`` fitted,
    with D7d's censored objective (a negative counts while it is above its
    store's floor, targeting the floor), repeated until that set settles."""
    if not free:
        return dict(base)
    active: set = set()
    weights = dict(base)
    for _ in range(CENSORED_FIT_ROUNDS):
        rows = heads + [n for i, n in enumerate(negatives) if i in active]
        targets = [m["apple"] for m in heads] + [
            floors[n["country"]] for i, n in enumerate(negatives) if i in active]
        residual = [t - _raw_with(base, m["c"]) for t, m in zip(targets, rows)]
        fitted = _ridge_fit([[m["c"][f] for f in free] for m in rows], residual)
        weights = {**base, **dict(zip(free, fitted))}
        above = {i for i, n in enumerate(negatives) if _estimate_with(weights, n["c"]) > floors[n["country"]]}
        if above == active:
            break
        active = above
    return weights


def _flip_and_swap(weights, items, estimator, folded):
    """Q4: the most one app's title flipped, and two neighbours swapped, move
    the estimate, over ``items`` (each app of the top ten flipped, every
    neighbouring pair swapped)."""

    import contextlib

    with _without_folding() if not folded else contextlib.nullcontext():
        return _largest_flip(weights, items, estimator), _largest_swap(weights, items, estimator)


def _mae(estimates, items):
    return sum(abs(e - m["apple"]) for e, m in zip(estimates, items)) / len(items) if items else 0.0


def judge_local_study(folder: Path, seed: int, write) -> dict:
    """Judge F, L1, L2 (and L1n, L2n if F fails) by the gates Q1 to Q7 of
    LOCAL_LANGUAGE_POPULARITY_PLAN.md section 2c, as registered."""

    from aso.services import DifficultyCalculator, PopularityEstimator

    estimator = PopularityEstimator()
    stores = LOCAL_TARGETS + LOCAL_GUARDS
    items = []
    for country in stores:
        for item in json.loads((folder / f"{country}.json").read_text()):
            if not item["competitors"]:
                continue
            item["c_unfolded"] = _components(estimator, item, False)
            item["c_folded"] = _components(estimator, item, True)
            items.append(item)
    floors = _week_floors(list(stores))

    def held_out(m):
        return (zlib.crc32(f"{seed}:{m['country']}:{m['term']}".encode()) % 1000) / 1000 < HELD_OUT_SHARE

    def view(rows, folded):
        return [{**m, "c": m["c_folded" if folded else "c_unfolded"]} for m in rows]

    train = [m for m in items if not held_out(m) and m["country"] in LOCAL_TARGETS]
    test = [m for m in items if held_out(m)]
    shipped = dict(estimator.V2_WEIGHTS)

    models = {"shipped": (False, shipped)}
    for name, (folded, free) in LOCAL_CANDIDATES.items():
        rows = view(train, folded)
        heads = [m for m in rows if m["apple"] is not None]
        negatives = [m for m in rows if m["apple"] is None]
        models[name] = (folded, _partial_censored_fit(shipped, free, heads, negatives, floors))

    test_heads = [m for m in test if m["apple"] is not None]
    test_negatives = [m for m in test if m["apple"] is None]
    local_heads = [m for m in test_heads if m["country"] in LOCAL_TARGETS and m["local"]]
    other_heads = [m for m in test_heads if m["country"] in LOCAL_TARGETS and not m["local"]]
    us_items = [m for m in test if m["country"] == "us"]

    def est(name, rows):
        folded, weights = models[name]
        return [_estimate_with(weights, m["c_folded" if folded else "c_unfolded"]) for m in rows]

    write(f"\n== Third study (D7g): {len(train)} training terms, {len(test_heads)} held-out head terms "
          f"({len(local_heads)} local), {len(test_negatives)} held-out negatives; floors {floors} ==")
    results = {}
    for name, (folded, weights) in models.items():
        head_est = est(name, test_heads)
        neg_est = est(name, test_negatives)
        flip, swap = _flip_and_swap(weights, view(test, folded), estimator, folded)
        r = {
            "weights": weights,
            "local_mae": _mae(est(name, local_heads), local_heads),
            "local_bias": (sum(e - m["apple"] for e, m in zip(est(name, local_heads), local_heads))
                           / len(local_heads)) if local_heads else 0.0,
            "local_store": {c: _mae(est(name, [m for m in local_heads if m["country"] == c]),
                                    [m for m in local_heads if m["country"] == c])
                            for c in LOCAL_TARGETS},
            "spearman": _spearman(head_est, [m["apple"] for m in test_heads]),
            "auc": _auc(head_est, neg_est),
            "negatives_high": sum(e > floors[m["country"]] for e, m in zip(neg_est, test_negatives)),
            "flip": flip, "swap": swap,
            "us_move": max((abs(a - b) for a, b in zip(est(name, us_items), est("shipped", us_items))), default=0),
            "guard": {c: (_mae(est(name, g), g), _spearman(est(name, g), [m["apple"] for m in g]))
                      for c in ("de", "jp") for g in [[m for m in test_heads if m["country"] == c]]},
            "other_mae": _mae(est(name, other_heads), other_heads),
        }
        results[name] = r
    base = results["shipped"]

    # Folding and difficulty: how far each held-out term's difficulty moves.
    calc = DifficultyCalculator()
    moves = {}
    for m in test:
        folded_score, _ = calc.calculate(m["competitors"], keyword=m["term"])
        with _without_folding():
            unfolded_score, _ = calc.calculate(m["competitors"], keyword=m["term"])
        moves.setdefault(m["country"], []).append(abs(folded_score - unfolded_score))
    us_difficulty_ok = max(moves.get("us", [0])) <= US_DIFFICULTY_MOVE
    write("  difficulty moved by folding (largest, mean): " + ", ".join(
        f"{c} {max(v)}/{sum(v) / len(v):.1f}" for c, v in moves.items()))

    for name, r in results.items():
        write(f"  {name:8} local mae={r['local_mae']:.2f} bias={r['local_bias']:+.2f} "
              f"spearman={r['spearman']:.3f} auc={r['auc']:.3f} negatives above floor={r['negatives_high']} "
              f"flip={r['flip']} swap={r['swap']} us move={r['us_move']} other mae={r['other_mae']:.2f}")
        write("           local mae per store: " + ", ".join(f"{c} {v:.1f}" for c, v in r["local_store"].items()))
        write("           guards: " + ", ".join(f"{c} mae {v[0]:.2f} spearman {v[1]:.3f}" for c, v in r["guard"].items()))
        if name == "shipped":
            continue
        folded = models[name][0]
        fitted = bool(LOCAL_CANDIDATES[name][1])
        q1 = (r["local_mae"] <= base["local_mae"] - Q1_GAIN if fitted else r["local_mae"] <= base["local_mae"]) \
            and all(r["local_store"][c] <= base["local_store"][c] + Q1_STORE_SLACK for c in LOCAL_TARGETS)
        q2 = r["spearman"] >= base["spearman"] - SHIPPED_TOLERANCE
        q3 = r["auc"] >= base["auc"] - SHIPPED_TOLERANCE and r["negatives_high"] <= base["negatives_high"] + 3
        q4 = r["flip"] <= max(17, base["flip"]) and r["swap"] <= max(38, base["swap"])
        q5 = r["us_move"] <= US_MAX_MOVE
        q6 = all(r["guard"][c][0] <= base["guard"][c][0] + GUARD_SLACK
                 and r["guard"][c][1] >= base["guard"][c][1] - SHIPPED_TOLERANCE for c in ("de", "jp"))
        q7 = r["other_mae"] <= base["other_mae"] + GUARD_SLACK
        qd = us_difficulty_ok if folded else True
        r["passes"] = all((q1, q2, q3, q4, q5, q6, q7, qd))
        write("           " + "  ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in
                                       (("Q1", q1), ("Q2", q2), ("Q3", q3), ("Q4", q4), ("Q5", q5),
                                        ("Q6", q6), ("Q7", q7), ("difficulty", qd)))
              + f"  weights {json.dumps({k: round(v, 4) for k, v in r['weights'].items() if k not in shipped})}")

    winner = decide_local_study(results)
    if winner:
        write(f"\n  Ships: candidate {winner}")
        write(json.dumps({k: round(v, 4) for k, v in results[winner]["weights"].items()}, indent=1))
    else:
        write("\n  No candidate passes every gate: the shipped estimator stays.")
    results["winner"] = winner
    return results


def decide_local_study(results: dict) -> str | None:
    """The registered decision (plan 2c): of L1 and L2 the passing one with
    the lower local error, L1 when within a point; F alone when only it
    passes; L1n and L2n judged the same way only when F fails; else None."""
    def pick(names):
        passing = [n for n in names if results[n].get("passes")]
        if not passing:
            return None
        best = min(passing, key=lambda n: results[n]["local_mae"])
        simpler = names[0]
        if best != simpler and simpler in passing and \
                results[simpler]["local_mae"] - results[best]["local_mae"] <= 1.0:
            return simpler
        return best

    if results["F"].get("passes"):
        return pick(["L1", "L2"]) or "F"
    return pick(["L1n", "L2n"])


# ── The fourth study (D7h): store scale ──────────────────────────────────
# STORE_SCALE_POPULARITY_PLAN.md section 3, registered before its test data
# was fetched.

SCALE_HELD_OUT = ("no", "se", "fi", "dk", "nl", "it", "kr", "br", "mx", "gb", "sk", "bg")
SCALE_BEYOND = ("tr", "sa", "de", "jp", "us")
BEYOND_RANK = 500
BEYOND_TERMS = 40
SCALE_CANDIDATES = {
    # name: (ratings at US scale, weights fitted on top of the shipped ones)
    "M1": (False, ["x_market"]),
    "M2": (True, []),
    "M3": (True, ["x_market"]),
}
G1_STORE_BIAS = 3.0
G1_MAX_BIAS = 6.0
G1_STORES_WITHIN = 10
G1_GAIN = 0.30
G4_SLACK = 1.0
G4_BIAS = 3.0
G4_STORES = ("tr", "sa")  # amended before any test result was read (plan, G4)
SCALE_BANDS = ((40, 50), (50, 57), (57, 65), (65, 101))


def beyond_rank_sample(country: str, rows: list[dict], excluded: set, seed: int) -> list[dict]:
    """J2: terms ranked below BEYOND_RANK in the store's whole list (each
    term once, by its highest popularity), none in ``excluded``."""
    best = {}
    for row in rows:
        if row["term"] not in best or row["popularity"] > best[row["term"]]:
            best[row["term"]] = row["popularity"]
    ranked = sorted(best, key=lambda t: (-best[t], t))
    pool = sorted(t for t in ranked[BEYOND_RANK:] if t not in excluded)
    random.Random(f"{seed}:{country}:beyond").shuffle(pool)
    return [{"term": t, "apple": best[t], "local": None, "kind": "beyond", "rank": ranked.index(t) + 1}
            for t in pool[:BEYOND_TERMS]]


def fetch_scale_study(folder: Path, train: Path, seed: int, write, *, itunes=None, limiter=None) -> None:
    """J1 (held-out stores) and J2 (beyond the top 500), into ``folder``."""
    from aso.apple_ads import storage
    from aso.models import AppleTopTerm
    from aso.services import ITunesSearchService
    from aso.throttle import AdaptiveITunesRateLimiter

    folder.mkdir(parents=True, exist_ok=True)
    itunes = itunes or ITunesSearchService()
    limiter = limiter or AdaptiveITunesRateLimiter()
    weeks = storage.load_apple_settings()["apple_ads"]["active_weeks"]
    vocabulary = us_vocabulary()

    def rows_of(country):
        week = weeks.get(country)
        if not week:
            raise CommandError(f"No active Apple week for '{country}'.")
        return week, list(AppleTopTerm.objects.filter(country=country, week=dt.date.fromisoformat(week))
                          .values("term", "popularity"))

    for country in SCALE_HELD_OUT:
        week, rows = rows_of(country)
        sample = local_study_sample(country, rows, vocabulary, set(), seed)
        _fetch_sample(folder / f"{country}.json", country, week, sample, write, itunes, limiter)
    for country in SCALE_BEYOND:
        week, rows = rows_of(country)
        cached = train / f"{country}.json"
        excluded = {i["term"] for i in json.loads(cached.read_text())} if cached.exists() else set()
        sample = beyond_rank_sample(country, rows, excluded, seed)
        _fetch_sample(folder / f"{country}_beyond.json", country, week, sample, write, itunes, limiter)


def _at_us_scale(competitors: list[dict], country: str) -> list[dict]:
    """M2: every rating count divided by the store's market size."""
    from aso import countries

    entry = countries.get(country)
    market = entry.market if entry and entry.market > 0 else 1.0
    return [{**c, "userRatingCount": c.get("userRatingCount", 0) / market} for c in competitors]


def _scale_components(estimator, competitors, term, country, scaled):
    return estimator.signal_components(_at_us_scale(competitors, country) if scaled else competitors, term, country)


def _scale_flip_swap(weights, items, estimator, scaled):
    """G6 for a candidate: the largest single title flip (top ten) and
    neighbour swap, with the candidate's own components."""
    flip = swap = 0
    for m in items:
        def est(comps, m=m):
            return _estimate_with(weights, _scale_components(estimator, comps, m["term"], m["country"], scaled))
        base = est(m["competitors"])
        for index in range(min(10, len(m["competitors"]))):
            comps = list(m["competitors"])
            comps[index] = _flip_title(comps[index], m["term"])
            flip = max(flip, abs(est(comps) - base))
        for index in range(len(m["competitors"]) - 1):
            comps = list(m["competitors"])
            comps[index], comps[index + 1] = comps[index + 1], comps[index]
            swap = max(swap, abs(est(comps) - base))
    return flip, swap


def _load(path: Path) -> list[dict]:
    return [m for m in json.loads(path.read_text()) if m["competitors"]] if path.exists() else []


def judge_scale_study(folder: Path, train: Path, seed: int, write) -> dict:
    """Fit M1 and M3 on the training data, judge every candidate on J1 and
    J2 by the gates G1 to G6, decide as registered."""
    from aso.services import PopularityEstimator

    estimator = PopularityEstimator()
    shipped = dict(estimator.V2_WEIGHTS)
    train_floors = {c: v["floor"] for c, v in json.loads((train / "floors.json").read_text()).items()}
    train_items = [m for c in train_floors for m in _load(train / f"{c}.json")]
    j1 = [m for c in SCALE_HELD_OUT for m in _load(folder / f"{c}.json")]
    j2 = [m for c in SCALE_BEYOND for m in _load(folder / f"{c}_beyond.json")]
    floors = {**_week_floors(list(SCALE_HELD_OUT)), **train_floors}

    def components(items, scaled):
        return [{**m, "c": _scale_components(estimator, m["competitors"], m["term"], m["country"], scaled)}
                for m in items]

    models = {"shipped": (False, shipped)}
    for name, (scaled, free) in SCALE_CANDIDATES.items():
        rows = components(train_items, scaled)
        heads = [m for m in rows if m["apple"] is not None]
        negatives = [m for m in rows if m["apple"] is None]
        models[name] = (scaled, _partial_censored_fit(shipped, free, heads, negatives, floors))

    j1_heads = [m for m in j1 if m["apple"] is not None]
    j1_negs = [m for m in j1 if m["apple"] is None]
    write(f"\n== Fourth study (D7h): {len(train_items)} training terms; J1 {len(j1_heads)} head terms and "
          f"{len(j1_negs)} negatives in {len(SCALE_HELD_OUT)} held-out stores; J2 {len(j2)} terms beyond the top "
          f"{BEYOND_RANK} ==")
    results = {}
    for name, (scaled, weights) in models.items():
        def est(items, scaled=scaled, weights=weights):
            return [_estimate_with(weights, _scale_components(estimator, m["competitors"], m["term"], m["country"],
                                                              scaled)) for m in items]
        head_est, neg_est, j2_est = est(j1_heads), est(j1_negs), est(j2)
        per_store = {}
        for c in SCALE_HELD_OUT:
            idx = [i for i, m in enumerate(j1_heads) if m["country"] == c]
            if not idx:
                continue
            errs = [head_est[i] - j1_heads[i]["apple"] for i in idx]
            per_store[c] = {
                "bias": sum(errs) / len(errs), "mae": sum(abs(e) for e in errs) / len(errs),
                "spearman": _spearman([head_est[i] for i in idx], [j1_heads[i]["apple"] for i in idx]),
                "local_bias": _mean([e for e, i in zip(errs, idx) if j1_heads[i]["local"]]),
                "other_bias": _mean([e for e, i in zip(errs, idx) if not j1_heads[i]["local"]]),
            }
        flip, swap = _scale_flip_swap(weights, j1, estimator, scaled)
        j2_errs = [e - m["apple"] for e, m in zip(j2_est, j2)]
        r = {
            "weights": weights, "per_store": per_store,
            "mae": _mae(head_est, j1_heads),
            "spearman": _mean([v["spearman"] for v in per_store.values()]),
            "auc": _auc(head_est, neg_est),
            "negatives_high": sum(e > floors[m["country"]] for e, m in zip(neg_est, j1_negs)),
            "j2_mae": _mean([abs(e) for e in j2_errs]), "j2_bias": _mean(j2_errs),
            "j2_store": {c: _mean([e for e, m in zip(j2_errs, j2) if m["country"] == c]) for c in SCALE_BEYOND},
            "bands": {f"{lo}-{hi - 1}": _mean([e - m["apple"] for e, m in zip(head_est, j1_heads) if lo <= m["apple"] < hi])
                      for lo, hi in SCALE_BANDS},
            "us": [e for e, m in zip(j2_est, j2) if m["country"] == "us"],
            "flip": flip, "swap": swap,
        }
        results[name] = r
    base = results["shipped"]
    for name, r in results.items():
        within = sum(abs(v["bias"]) <= G1_STORE_BIAS for v in r["per_store"].values())
        worst = max(abs(v["bias"]) for v in r["per_store"].values())
        write(f"  {name:8} J1 mae={r['mae']:.2f} stores within 3={within}/{len(r['per_store'])} worst bias={worst:.1f} "
              f"spearman={r['spearman']:.3f} auc={r['auc']:.3f} negatives above floor={r['negatives_high']} "
              f"J2 mae={r['j2_mae']:.2f} bias={r['j2_bias']:+.2f} flip={r['flip']} swap={r['swap']}")
        write("           J1 bias per store: " + ", ".join(
            f"{c} {v['bias']:+.1f}" for c, v in r["per_store"].items()))
        write("           J1 local/other bias: " + ", ".join(
            f"{c} {v['local_bias']:+.1f}/{v['other_bias']:+.1f}" for c, v in r["per_store"].items()))
        write("           J2 bias per store: " + ", ".join(f"{c} {v:+.1f}" for c, v in r["j2_store"].items()))
        write("           J1 bias by Apple value: " + ", ".join(f"{b} {v:+.1f}" for b, v in r["bands"].items()))
        if name == "shipped":
            continue
        g1 = within >= G1_STORES_WITHIN and worst <= G1_MAX_BIAS and r["mae"] <= base["mae"] * (1 - G1_GAIN)
        g2 = r["spearman"] >= base["spearman"] - SHIPPED_TOLERANCE
        g3 = r["auc"] >= base["auc"] - SHIPPED_TOLERANCE and r["negatives_high"] <= base["negatives_high"] + 3
        g4 = r["j2_mae"] <= base["j2_mae"] + G4_SLACK and all(abs(r["j2_store"][c]) <= G4_BIAS for c in G4_STORES)
        g5 = r["us"] == base["us"]
        g6 = r["flip"] <= max(17, base["flip"]) and r["swap"] <= max(38, base["swap"])
        r["passes"] = all((g1, g2, g3, g4, g5, g6))
        write("           " + "  ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in
                                       (("G1", g1), ("G2", g2), ("G3", g3), ("G4", g4), ("G5", g5), ("G6", g6)))
              + f"  weights {json.dumps({k: round(v, 4) for k, v in r['weights'].items() if k not in shipped})}")
    winner = decide_scale_study(results)
    write(f"\n  Ships: candidate {winner}" if winner else "\n  No candidate passes every gate: the shipped estimator stays.")
    results["winner"] = winner
    return results


def _mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def decide_scale_study(results: dict) -> str | None:
    """The registered decision: the lowest J1 error among passing candidates,
    M2 then M1 then M3 when within a point."""
    passing = [n for n in ("M2", "M1", "M3") if results.get(n, {}).get("passes")]
    if not passing:
        return None
    best = min(results[n]["mae"] for n in passing)
    return next(n for n in passing if results[n]["mae"] - best <= 1.0)


# ── The fifth study (D7i): Apple's own floor as the store scale ──────────
# STORE_SCALE_POPULARITY_PLAN.md section 6, registered before its test data
# was fetched.

FLOOR_HELD_OUT = ("in", "fr", "id", "ca", "es", "ar", "be", "il", "ch", "at", "ie", "nz", "hr", "kw")
FLOOR_BEYOND = ("eg", "hk", "ae", "co", "my", "kz", "tw", "us")
FLOOR_NEIGHBOURS = {"at": ("de",), "ch": ("de",), "ie": ("gb",), "nz": ("gb",), "ar": ("mx",), "be": ("fr",),
                    "us": ("gb", "ca", "au")}
BELOW_LIST_PER_STORE = 12
BELOW_LIST_US = 24
US_FLOOR_WEEK_FLOOR = 40
H1_STORES_WITHIN = 12
H1_STORE_BIAS = 3.0
H1_MAX_BIAS = 6.0
H1_GAIN = 0.30
H3_SLACK = 0.10
H4_SLACK = 1.0
H4_BIAS = 3.0
H4_STORE_BIAS = 6.0
HU_GAIN = 0.20


def below_list_sample(country: str, own: set, neighbour_rows: dict, seed: int, count: int) -> list[dict]:
    """K3: terms of one to three words in a same-language neighbour's list of
    the same week, absent from the store's own list (Apple puts them below
    the store's floor), spread evenly over the neighbours."""
    rng = random.Random(f"{seed}:{country}:below")
    picked, seen = [], set()
    pools = []
    for neighbour, terms in sorted(neighbour_rows.items()):
        pool = sorted(t for t in terms if t not in own and 1 <= len(t.split()) <= 3)
        rng.shuffle(pool)
        pools.append((neighbour, pool))
    per = -(-count // len(pools))
    for neighbour, pool in pools:
        for term in pool:
            if len([p for p in picked if p["from"] == neighbour]) >= per or len(picked) >= count:
                break
            if term not in seen:
                seen.add(term)
                picked.append({"term": term, "apple": None, "local": None, "kind": "below_list", "from": neighbour})
    return picked


def fetch_floor_study(folder: Path, train: Path, seed: int, write, *, itunes=None, limiter=None) -> None:
    """K1 (held-out stores, with the US invented negatives), K2 (beyond the
    top 500) and K3 (real below-list keywords), into ``folder``."""
    from aso.apple_ads import storage
    from aso.models import AppleTopTerm
    from aso.services import ITunesSearchService
    from aso.throttle import AdaptiveITunesRateLimiter

    folder.mkdir(parents=True, exist_ok=True)
    itunes = itunes or ITunesSearchService()
    limiter = limiter or AdaptiveITunesRateLimiter()
    weeks = storage.load_apple_settings()["apple_ads"]["active_weeks"]
    vocabulary = us_vocabulary()

    def rows_of(country):
        week = weeks.get(country)
        if not week:
            raise CommandError(f"No active Apple week for '{country}'.")
        return week, list(AppleTopTerm.objects.filter(country=country, week=dt.date.fromisoformat(week))
                          .values("term", "popularity"))

    us_seen = {i["term"] for i in json.loads((train / "us.json").read_text())} if (train / "us.json").exists() else set()
    for country in FLOOR_HELD_OUT + ("us",):
        week, rows = rows_of(country)
        sample = local_study_sample(country, rows, vocabulary, {("us", t) for t in us_seen}, seed)
        if country == "us":
            sample = [m for m in sample if m["apple"] is None]
        _fetch_sample(folder / f"{country}.json", country, week, sample, write, itunes, limiter)
    for country in FLOOR_BEYOND:
        week, rows = rows_of(country)
        cached = train / f"{country}.json"
        excluded = {i["term"] for i in json.loads(cached.read_text())} if cached.exists() else set()
        sample = beyond_rank_sample(country, rows, excluded, seed)
        _fetch_sample(folder / f"{country}_beyond.json", country, week, sample, write, itunes, limiter)
    for country, neighbours in FLOOR_NEIGHBOURS.items():
        week, rows = rows_of(country)
        own = {r["term"] for r in rows}
        neighbour_rows = {n: {r["term"] for r in rows_of(n)[1]} for n in neighbours}
        count = BELOW_LIST_US if country == "us" else BELOW_LIST_PER_STORE
        sample = below_list_sample(country, own, neighbour_rows, seed, count)
        _fetch_sample(folder / f"{country}_below.json", country, week, sample, write, itunes, limiter)


def _floor_of(country: str, week: str, cache: dict) -> int:
    """The lowest Apple value of a storefront's week, from the copy."""
    from django.db.models import Min

    from aso.models import AppleTopTerm

    key = (country, week)
    if key not in cache:
        cache[key] = AppleTopTerm.objects.filter(
            country=country, week=dt.date.fromisoformat(week)).aggregate(low=Min("popularity"))["low"]
    return cache[key]


def predicted_floors(week: str, exclude: str | None = None) -> tuple[float, float]:
    """U: floor = a + b x log10(market) over every served store of ``week``
    but ``exclude`` (least squares)."""
    from django.db.models import Min

    from aso import countries
    from aso.models import AppleTopTerm

    xs, ys = [], []
    for row in (AppleTopTerm.objects.filter(week=dt.date.fromisoformat(week))
                .values("country").annotate(low=Min("popularity"))):
        entry = countries.get(row["country"])
        if row["country"] in (exclude, "us") or not entry or entry.market <= 0:
            continue
        xs.append(math.log10(entry.market))
        ys.append(row["low"])
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return my - b * mx, b


def judge_floor_study(folder: Path, train: Path, seen: Path, write) -> dict:
    """Fit F2 on every seen term, judge shipped, F1, F2 and U by H1 to H6 and
    HU, decide as registered."""
    from aso import countries
    from aso.services import PopularityEstimator

    estimator = PopularityEstimator()
    shipped = dict(estimator.V2_WEIGHTS)
    floors_cache: dict = {}
    train_floors = json.loads((train / "floors.json").read_text())
    for country, value in train_floors.items():
        floors_cache[(country, value["week"])] = value["floor"]

    def prepared(items):
        out = []
        for m in items:
            floor = _floor_of(m["country"], m["week"], floors_cache)
            us_floor = US_FLOOR_WEEK_FLOOR
            c = estimator.signal_components(m["competitors"], m["term"], m["country"])
            c["x_shift"] = 0.0 if m["country"] == "us" else float(floor - us_floor)
            out.append({**m, "c": c, "floor": floor})
        return out

    seen_items = prepared(
        [m for c in train_floors for m in _load(train / f"{c}.json")]
        + [m for c in SCALE_HELD_OUT for m in _load(seen / f"{c}.json")]
        + [m for c in SCALE_BEYOND for m in _load(seen / f"{c}_beyond.json")])
    k1 = prepared([m for c in FLOOR_HELD_OUT for m in _load(folder / f"{c}.json")])
    us_neg = prepared(_load(folder / "us.json"))
    k2 = prepared([m for c in FLOOR_BEYOND for m in _load(folder / f"{c}_beyond.json")])
    k3 = prepared([m for c in FLOOR_NEIGHBOURS if c != "us" for m in _load(folder / f"{c}_below.json")])
    k3_us = prepared(_load(folder / "us_below.json"))

    seen_heads = [m for m in seen_items if m["apple"] is not None]
    seen_negs = [m for m in seen_items if m["apple"] is None]
    seen_floors = {}
    for m in seen_negs:
        seen_floors[m["country"]] = m["floor"]
    f2 = _partial_censored_fit({**shipped, "x_shift": 0.0}, ["x_shift"], seen_heads,
                               [{**m, "country": m["country"]} for m in seen_negs],
                               {**seen_floors, **{m["country"]: m["floor"] for m in seen_heads}})
    week = k1[0]["week"]
    u_fits = {c: predicted_floors(week, exclude=c) for c in FLOOR_HELD_OUT}

    def u_shift(m):
        if m["country"] == "us":
            return 0.0
        a, b = u_fits.get(m["country"]) or predicted_floors(week, exclude=m["country"])
        entry = countries.get(m["country"])
        return a + b * math.log10(entry.market) - US_FLOOR_WEEK_FLOOR

    models = {
        "shipped": lambda m: _estimate_with(shipped, m["c"]),
        "F1": lambda m: _estimate_with({**shipped, "x_shift": 1.0}, m["c"]),
        "F2": lambda m: _estimate_with(f2, m["c"]),
        "U": lambda m: _estimate_with({**shipped, "x_shift": 1.0}, {**m["c"], "x_shift": u_shift(m)}),
    }
    k1_heads = [m for m in k1 if m["apple"] is not None]
    k1_negs = [m for m in k1 if m["apple"] is None]
    write(f"\n== Fifth study (D7i): {len(seen_items)} seen terms; K1 {len(k1_heads)} head terms and {len(k1_negs)} "
          f"invented negatives in {len(FLOOR_HELD_OUT)} stores, {len(us_neg)} US invented negatives; K2 {len(k2)} "
          f"beyond the top {BEYOND_RANK}; K3 {len(k3)} below-list terms, {len(k3_us)} in the US ==")
    write(f"  F2 k = {f2['x_shift']:.3f}; floors " + ", ".join(
        f"{c} {_floor_of(c, week, floors_cache)}" for c in FLOOR_HELD_OUT))
    results = {}
    for name, est in models.items():
        per_store = {}
        for c in FLOOR_HELD_OUT:
            heads = [m for m in k1_heads if m["country"] == c]
            if not heads:
                continue
            e = [est(m) for m in heads]
            errs = [x - m["apple"] for x, m in zip(e, heads)]
            negs = [est(m) for m in k1_negs + k3 if m["country"] == c]
            per_store[c] = {"bias": _mean(errs), "mae": _mean(abs(x) for x in errs),
                            "spearman": _spearman(e, [m["apple"] for m in heads]),
                            "auc": _auc(e, negs) if negs else None}
        k2_errs = [est(m) - m["apple"] for m in k2]
        r = {
            "per_store": per_store,
            "mae": _mean(abs(est(m) - m["apple"]) for m in k1_heads),
            "spearman": _mean(v["spearman"] for v in per_store.values()),
            "auc": _mean(v["auc"] for v in per_store.values() if v["auc"] is not None),
            "below_share": _mean(est(m) > m["floor"] for m in k3),
            "below_share_us": _mean(est(m) > m["floor"] for m in k3_us),
            "invented_share": _mean(est(m) > m["floor"] for m in k1_negs),
            "invented_share_us": _mean(est(m) > m["floor"] for m in us_neg),
            "k2_mae": _mean(abs(e) for e in k2_errs), "k2_bias": _mean(k2_errs),
            "k2_store": {c: _mean(e for e, m in zip(k2_errs, k2) if m["country"] == c) for c in FLOOR_BEYOND},
            "us": [est(m) for m in k2 + us_neg + k3_us if m["country"] == "us"],
            "bands_by_app": {f"{lo}-{hi - 1}": _mean(m["apple"] for m in k1_heads if lo <= est(m) < hi)
                             for lo, hi in SCALE_BANDS},
        }
        if name in ("shipped", "F1", "F2"):
            weights = {"shipped": shipped, "F1": {**shipped, "x_shift": 1.0}, "F2": f2}[name]
            r["flip"], r["swap"] = _floor_flip_swap(weights, k1, estimator)
        results[name] = r
    base = results["shipped"]
    for name, r in results.items():
        within = sum(abs(v["bias"]) <= H1_STORE_BIAS for v in r["per_store"].values())
        worst = max(abs(v["bias"]) for v in r["per_store"].values())
        write(f"  {name:8} K1 mae={r['mae']:.2f} stores within 3={within}/{len(r['per_store'])} worst={worst:.1f} "
              f"spearman={r['spearman']:.3f} auc={r['auc']:.3f} | above floor: below-list {r['below_share']:.0%} "
              f"(US {r['below_share_us']:.0%}), invented {r['invented_share']:.0%} (US {r['invented_share_us']:.0%}) "
              f"| K2 mae={r['k2_mae']:.2f} bias={r['k2_bias']:+.2f}" + (f" flip={r['flip']} swap={r['swap']}" if "flip" in r else ""))
        write("           K1 bias per store: " + ", ".join(f"{c} {v['bias']:+.1f}" for c, v in r["per_store"].items()))
        write("           K2 bias per store: " + ", ".join(f"{c} {v:+.1f}" for c, v in r["k2_store"].items()))
        write("           Apple's mean when the app says: " + ", ".join(
            f"{b} {v:.1f}" for b, v in r["bands_by_app"].items()))
        if name == "shipped":
            continue
        h1 = within >= H1_STORES_WITHIN and worst <= H1_MAX_BIAS and r["mae"] <= base["mae"] * (1 - H1_GAIN)
        h2 = r["spearman"] >= base["spearman"] - SHIPPED_TOLERANCE
        h3 = (r["below_share"] <= r["below_share_us"] + H3_SLACK
              and r["invented_share"] <= r["invented_share_us"] + H3_SLACK
              and r["auc"] >= base["auc"] - SHIPPED_TOLERANCE)
        h4 = (r["k2_mae"] <= base["k2_mae"] + H4_SLACK and abs(r["k2_bias"]) <= H4_BIAS
              and all(abs(v) <= H4_STORE_BIAS for v in r["k2_store"].values()))
        h5 = r["us"] == base["us"]
        if name == "U":
            hu = r["mae"] <= base["mae"] * (1 - HU_GAIN) and all(
                v["mae"] <= base["per_store"][c]["mae"] for c, v in r["per_store"].items())
            r["passes"] = hu
            write(f"           HU {'PASS' if hu else 'FAIL'}")
            continue
        h6 = r["flip"] <= max(17, base["flip"]) and r["swap"] <= max(38, base["swap"])
        r["passes"] = all((h1, h2, h3, h4, h5, h6))
        write("           " + "  ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in
                                       (("H1", h1), ("H2", h2), ("H3", h3), ("H4", h4), ("H5", h5), ("H6", h6))))
    winner = decide_floor_study(results)
    write(f"\n  Ships: {winner}" if winner else "\n  Neither F passes every gate: the shipped estimator stays.")
    write(f"  Stores Apple does not serve: {'U' if results['U'].get('passes') else 'the shipped estimate'}")
    results["winner"] = winner
    return results


def _floor_flip_swap(weights, items, estimator):
    flip = swap = 0
    for m in items:
        def est(comps, m=m):
            c = estimator.signal_components(comps, m["term"], m["country"])
            c["x_shift"] = m["c"]["x_shift"]
            return _estimate_with(weights, c)
        base = est(m["competitors"])
        for index in range(min(10, len(m["competitors"]))):
            comps = list(m["competitors"])
            comps[index] = _flip_title(comps[index], m["term"])
            flip = max(flip, abs(est(comps) - base))
        for index in range(len(m["competitors"]) - 1):
            comps = list(m["competitors"])
            comps[index], comps[index + 1] = comps[index + 1], comps[index]
            swap = max(swap, abs(est(comps) - base))
    return flip, swap


def decide_floor_study(results: dict) -> str | None:
    """F1 if it passes; F2 instead only if it passes and is more than a point
    better on K1."""
    f1, f2 = results.get("F1", {}), results.get("F2", {})
    if f2.get("passes") and (not f1.get("passes") or f1["mae"] - f2["mae"] > 1.0):
        return "F2"
    return "F1" if f1.get("passes") else None


# ── The sixth study (D7j): the App Store's suggestions as a guard ───────
# STORE_SCALE_POPULARITY_PLAN.md section 8, registered before its test data
# was fetched. Nothing is fitted: the candidate G is F1 (the shipped
# estimate plus Apple's floor shift, capped) with no popularity for a phrase
# the App Store offers no completion of (aso.suggestions).

GUARD_STORES = ("vn", "ph", "kh", "mn", "jo", "cy", "ee", "lv", "cl", "za")
GUARD_GIBBERISH_STORES = ("us", "vn", "kh", "mn", "jo", "ee")
# Each verified on 2026-12-04: 9 or 10 of the store's 10 most popular listed
# terms that no other store lists were suggested under it.
STUDY_STOREFRONT_IDS = {
    "us": 143441, "vn": 143471, "ph": 143474, "kh": 143579, "mn": 143592, "jo": 143528,
    "cy": 143557, "ee": 143518, "lv": 143519, "cl": 143483, "za": 143472,
}
GUARD_SHIFT_CAP = 20
GUARD_US_TERMS = 60
GIBBERISH_SEED = 2026
GIBBERISH_PER_KIND = 15
CANARY_TERMS = 10
S1_SHARE = 0.90
S2_SHARE = 0.01
S2_STORE_MAX = 2
S3_SHARE = 0.01
S4_SHARE = 0.80
_KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
_CONSONANTS, _VOWELS = "bcdfghjklmnprstvwxz", "aeiou"


def gibberish_sample(seed: int, per_kind: int) -> list[dict]:
    """Phrases nobody searches, of four kinds: random letters, keyboard mash,
    a pronounceable made-up word and two of them."""
    rng = random.Random(seed)

    def pronounceable():
        return "".join(rng.choice(_CONSONANTS) + rng.choice(_VOWELS) for _ in range(rng.randint(2, 4)))

    def mash():
        row = rng.choice(_KEYBOARD_ROWS)
        return "".join(rng.choice(row + rng.choice(_KEYBOARD_ROWS)) for _ in range(rng.randint(5, 10)))

    kinds = {
        "gib_letters": lambda: "".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(rng.randint(4, 9))),
        "gib_mash": mash,
        "gib_pronounceable": pronounceable,
        "gib_two_words": lambda: f"{pronounceable()} {pronounceable()}",
    }
    return [{"term": make(), "apple": None, "local": None, "kind": kind}
            for kind, make in kinds.items() for _ in range(per_kind)]


def canary_terms(country: str, week: str) -> list[str]:
    """The store's most popular listed terms of ``week`` that no other store
    lists: the check that its storefront id is the right one."""
    from django.db.models import Max

    from aso.models import AppleTopTerm

    rows = (AppleTopTerm.objects.filter(country=country, week=dt.date.fromisoformat(week))
            .values("term").annotate(p=Max("popularity")).order_by("-p", "term"))
    picked = []
    for row in rows:
        if not AppleTopTerm.objects.filter(term=row["term"]).exclude(country=country).exists():
            picked.append(row["term"])
        if len(picked) == CANARY_TERMS:
            break
    return picked


def _seen_terms(dirs: list[Path]) -> set:
    seen = set()
    for folder in dirs:
        for path in folder.glob("*.json"):
            if path.name in ("floors.json", "out.json"):
                continue
            try:
                for item in json.loads(path.read_text()):
                    seen.add((item.get("country"), item.get("term")))
            except (ValueError, TypeError, AttributeError):
                continue
    return seen


def _add_suggestions(cache: Path, field: str, write) -> None:
    """Fetch the App Store's suggestions for every item of ``cache`` into
    ``field`` (None when the call failed), resuming."""
    from aso.suggestions import fetch_suggestions

    items = json.loads(cache.read_text())
    todo = [m for m in items if field not in m]
    write(f"{cache.stem}: suggestions ({field}) for {len(todo)} of {len(items)}")
    for index, m in enumerate(todo):
        hints = None
        for _attempt in range(3):
            hints = fetch_suggestions(m["term"], STUDY_STOREFRONT_IDS[m["country"]])
            time.sleep(0.8)
            if hints is not None:
                break
            time.sleep(3)
        m[field] = hints
        m[f"{field}_at"] = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
        if index % 20 == 0:
            _write_atomic(cache, items)
    _write_atomic(cache, items)


def fetch_guard_study(folder: Path, seen_dirs: list[Path], seed: int, write, *, itunes=None, limiter=None) -> None:
    """T1 (gibberish), T2 (Apple-listed terms and invented negatives in ten
    unseen stores) and T2-US (a fresh US sample), with competitors and the
    first pass of suggestions."""
    from aso.apple_ads import storage
    from aso.models import AppleTopTerm
    from aso.services import ITunesSearchService
    from aso.throttle import AdaptiveITunesRateLimiter

    folder.mkdir(parents=True, exist_ok=True)
    itunes = itunes or ITunesSearchService()
    limiter = limiter or AdaptiveITunesRateLimiter()
    weeks = storage.load_apple_settings()["apple_ads"]["active_weeks"]
    vocabulary = us_vocabulary()
    seen = _seen_terms(seen_dirs)

    def rows_of(country):
        week = weeks.get(country)
        if not week:
            raise CommandError(f"No active Apple week for '{country}'.")
        return week, list(AppleTopTerm.objects.filter(country=country, week=dt.date.fromisoformat(week))
                          .values("term", "popularity"))

    canaries = {}
    for country in GUARD_STORES:
        week, rows = rows_of(country)
        canaries[country] = canary_terms(country, week)
        excluded = seen | {(country, t) for t in canaries[country]}
        sample = local_study_sample(country, rows, vocabulary, excluded, seed)
        _fetch_sample(folder / f"{country}.json", country, week, sample, write, itunes, limiter)
    week, rows = rows_of("us")
    best = {}
    for row in rows:
        best[row["term"]] = max(best.get(row["term"], 0), row["popularity"])
    pool = sorted(t for t in best if ("us", t) not in seen)
    random.Random(f"{seed}:us:guard").shuffle(pool)
    us_sample = [{"term": t, "apple": best[t], "local": False, "kind": "head"} for t in pool[:GUARD_US_TERMS]]
    _fetch_sample(folder / "us.json", "us", week, us_sample, write, itunes, limiter)
    gibberish = gibberish_sample(GIBBERISH_SEED, GIBBERISH_PER_KIND)
    for country in GUARD_GIBBERISH_STORES:
        _fetch_sample(folder / f"{country}_gibberish.json", country, weeks[country], gibberish, write, itunes, limiter)
    _write_atomic(folder / "canaries.json", canaries)
    for path in sorted(folder.glob("*.json")):
        if path.name != "canaries.json":
            _add_suggestions(path, "hints", write)


def repeat_guard_study(folder: Path, write) -> None:
    """The second pass of suggestions, for S3 (at least three hours after
    the first)."""
    for path in sorted(folder.glob("*.json")):
        if path.name != "canaries.json":
            _add_suggestions(path, "hints_repeat", write)


def guard_blank(m: dict, field: str = "hints") -> bool | None:
    """G's guard for one item: True when the App Store offered no completion,
    None when the call failed (the guard then does not apply)."""
    from aso.suggestions import offers_completion

    hints = m.get(field)
    if hints is None:
        return None
    return not offers_completion(m["term"], hints)


def judge_guard_study(folder: Path, write) -> dict:
    """Judge G by S1 to S4 as registered, and report F1 in the ten stores."""
    from aso.services import PopularityEstimator

    estimator = PopularityEstimator()
    shipped = dict(estimator.V2_WEIGHTS)
    floors: dict = {}

    def prepared(items):
        out = []
        for m in items:
            floor = _floor_of(m["country"], m["week"], floors)
            c = estimator.signal_components(m["competitors"], m["term"], m["country"])
            raw = 0.0 if m["country"] == "us" else float(floor - US_FLOOR_WEEK_FLOOR)
            out.append({**m, "c": c, "floor": floor, "shift_raw": raw})
        return out

    def raw_load(path):  # gibberish keeps phrases Apple returns no apps for
        return json.loads(path.read_text()) if path.exists() else []

    t2 = prepared([m for c in GUARD_STORES for m in _load(folder / f"{c}.json")])
    t2_us = prepared(_load(folder / "us.json"))
    t1_all = [m for c in GUARD_GIBBERISH_STORES for m in raw_load(folder / f"{c}_gibberish.json")]
    t1 = prepared([m for m in t1_all if m["competitors"]])

    def est(m, cap=True):
        if m["c"] is None:
            return None
        shift = min(GUARD_SHIFT_CAP, m["shift_raw"]) if cap else m["shift_raw"]
        return _estimate_with({**shipped, "x_shift": 1.0}, {**m["c"], "x_shift": shift})

    listed = [m for m in t2 + t2_us if m["apple"] is not None]
    invented = [m for m in t2 if m["apple"] is None]
    write(f"\n== Sixth study (D7j): T1 {len(t1_all)} gibberish phrases in {len(GUARD_GIBBERISH_STORES)} stores; "
          f"T2 {len([m for m in t2 if m['apple'] is not None])} listed terms and {len(invented)} invented in "
          f"{len(GUARD_STORES)} stores; T2-US {len(t2_us)} ==")
    failed = sum(guard_blank(m) is None for m in t1_all + t2 + t2_us)
    write(f"  suggestion calls failed: {failed}")

    # S1: gibberish, per store, the three kinds pooled; pronounceable reported.
    s1_store = {}
    for c in GUARD_GIBBERISH_STORES:
        mine = [m for m in t1_all if m["country"] == c and m["kind"] != "gib_pronounceable"]
        s1_store[c] = _mean(guard_blank(m) is True for m in mine)
    pron = [m for m in t1_all if m["kind"] == "gib_pronounceable"]
    s1 = all(v >= S1_SHARE for v in s1_store.values())
    write("  S1 gibberish with no popularity (letters, mash, two words): " + ", ".join(
        f"{c} {v:.0%}" for c, v in s1_store.items()) + f"  pronounceable {_mean(guard_blank(m) is True for m in pron):.0%}"
          f"  {'PASS' if s1 else 'FAIL'}")
    with_apps = [m for m in t1 if est(m) is not None]
    write(f"  today: {len(with_apps)} of {len(t1_all)} gibberish phrases return apps; shipped estimate median "
          f"{sorted(_estimate_with(shipped, m['c']) for m in with_apps)[len(with_apps) // 2] if with_apps else '-'}, "
          f"above the store floor {_mean(_estimate_with(shipped, m['c']) > m['floor'] for m in with_apps):.0%}")
    left = [m for m in t1_all if guard_blank(m) is False]
    write("  gibberish still completed: " + ", ".join(f"{m['country']} {m['term']!r}" for m in left[:20]))

    # S2: listed terms the guard would blank.
    blanked = [m for m in listed if guard_blank(m) is True]
    per_store = {c: sum(m["country"] == c for m in blanked) for c in GUARD_STORES + ("us",)}
    s2 = len(blanked) <= S2_SHARE * len(listed) and max(per_store.values()) <= S2_STORE_MAX
    write(f"  S2 listed terms with no popularity: {len(blanked)} of {len(listed)} ({len(blanked) / max(1, len(listed)):.1%}), "
          f"most in one store {max(per_store.values())}  {'PASS' if s2 else 'FAIL'}")
    write("     " + ", ".join(f"{m['country']} {m['term']!r} ({m['apple']}, local {m['local']})" for m in blanked))

    # S3: the same calls again, hours later.
    both = [m for m in t1_all + t2 + t2_us if "hints_repeat" in m
            and guard_blank(m) is not None and guard_blank(m, "hints_repeat") is not None]
    flips = [m for m in both if guard_blank(m) != guard_blank(m, "hints_repeat")]
    s3 = bool(both) and len(flips) <= S3_SHARE * len(both)
    write(f"  S3 changed between passes: {len(flips)} of {len(both)}  {'PASS' if s3 else 'FAIL'}  "
          + ", ".join(f"{m['country']} {m['term']!r} ({m['kind']})" for m in flips[:15]))

    # S4: invented keywords.
    s4_share = _mean(guard_blank(m) is True for m in invented)
    s4 = s4_share >= S4_SHARE
    write(f"  S4 invented keywords with no popularity: {s4_share:.0%} of {len(invented)}  {'PASS' if s4 else 'FAIL'}")

    # Reported: F1 (capped and not) against shipped in the ten stores.
    heads = [m for m in t2 if m["apple"] is not None]
    write("  F1 in the ten stores (mean error / bias; shipped -> F1 capped at +20 -> F1 uncapped):")
    for c in GUARD_STORES:
        mine = [m for m in heads if m["country"] == c]
        if not mine:
            continue
        row = []
        for f in (lambda m: _estimate_with(shipped, m["c"]), est, lambda m: est(m, cap=False)):
            errs = [f(m) - m["apple"] for m in mine]
            row.append(f"{_mean(abs(e) for e in errs):.1f}/{_mean(errs):+.1f}")
        write(f"     {c} (floor {mine[0]['floor']}, n {len(mine)}): " + " -> ".join(row)
              + f"  local {_mean(est(m) - m['apple'] for m in mine if m['local']):+.1f} "
                f"other {_mean(est(m) - m['apple'] for m in mine if not m['local']):+.1f}")
    for label, f in (("shipped", lambda m: _estimate_with(shipped, m["c"])), ("F1", est)):
        write(f"     pooled {label}: mean error {_mean(abs(f(m) - m['apple']) for m in heads):.2f}, "
              f"invented above floor {_mean(f(m) > m['floor'] for m in invented):.0%}")
    passes = all((s1, s2, s3, s4))
    write(f"\n  G {'passes every gate' if passes else 'fails'}: S1 {s1} S2 {s2} S3 {s3} S4 {s4}")
    return {"S1": s1, "S2": s2, "S3": s3, "S4": s4, "passes": passes, "blanked": blanked, "flips": flips}
