"""Is Google Play worth it? The answer on Discover's Google Play tab, from figures already read.

An App Store app's rivals are looked for on Google Play (the Mac app does that), and each one's
number of ratings on both stores says how many people use it there: ratings follow downloads, so
the ratio of the two is how much bigger or smaller the audience on Google Play is for apps like
the reader's. That is reach, never earnings: people pay for apps differently on Google Play, so
the answer says so and never promises money (owner, 2026-12-22).

Two questions, by whether the reader's own app is on Google Play:
  not there   Is Google Play worth it? How many people apps like it reach there.
  there       Is more work on Google Play worth it? How it does there next to its rivals.

Pure: figures in, words out, no database and no network, so the free edition's sample preview
(aso/play_market_preview.py) and Pro's live page say it the same way.
"""

from __future__ import annotations

# Rivals' ratings on Google Play against the App Store at or above this: more people there.
MORE = 1.0
# Below this: far fewer people there.
FEWER = 0.4
# The reader's own app is behind its rivals on Google Play below this share of their ratio.
BEHIND = 0.7

NOTE = ("Ratings and installs show how many people use an app, not what it earns. "
        "People pay for apps differently on Google Play, so earnings there can be higher or lower "
        "than on the App Store.")


def times(ratio: float) -> str:
    """'2.5 times as many', '0.7 times as many'."""
    shown = f"{ratio:.1f}".rstrip("0").rstrip(".") if ratio < 10 else f"{ratio:.0f}"
    return f"{shown} times as many"


def _round(n: float) -> int:
    """An estimate, rounded so it does not look measured: 8,000, not 7,962."""
    if n >= 10_000:
        return int(round(n, -3))
    if n >= 1_000:
        return int(round(n, -2))
    return int(round(n, -1))


def rival_ratio(rows: list[dict]) -> tuple[float | None, int, int]:
    """(Google Play ratings over App Store ratings, Google Play total, App Store total) for the
    rivals found on Google Play with ratings on both stores; ratio None when none has."""
    both = [r for r in rows if r.get("found") and r.get("gp_ratings") is not None and r.get("as_ratings")]
    gp, apple = sum(r["gp_ratings"] for r in both), sum(r["as_ratings"] for r in both)
    return (gp / apple if apple else None), gp, apple


# What a read of App Store ratings under way says next to its progress, by its state.
COLLECTING_NEXT = {
    "reading": "The answer appears here when they are all in.",
    "paused": "Paused while other App Store work runs, and carries on by itself.",
    "refused": "The App Store did not answer. RespectASO tries again by itself.",
}


def verdict(*, short: str, own: dict, rows: list[dict], checked: bool, downloads: dict | None = None,
            collecting: dict | None = None) -> dict:
    """{"tone", "word", "headline", "reasons", "note", "title", "lead"} for the page.

    ``own``: {"on_play", "as_ratings", "gp_ratings", "installs"}; ``rows``: the rivals,
    {"name", "found", "as_ratings", "gp_ratings", "installs", "installs_min"}; ``checked``: every
    rival looked for; ``downloads``: {"play", "total", "days"} from the reader's own reports, or None;
    ``collecting``: {"done", "total"} countries while the App Store ratings are still being collected
    in every country, else None.
    tone: "good", "some", "low", "none" (nothing to go on), "wait" (still looking) or "collect"."""
    on_play = bool(own.get("on_play"))
    title = f"Is more work on Google Play worth it for {short}?" if on_play else f"Is Google Play worth it for {short}?"
    lead = (f"Whether more work on Google Play can bring {short} more downloads, next to its rivals."
            if on_play else
            f"How many people apps like {short} reach on Google Play, before you build for it.")
    base = {"title": title, "lead": lead, "note": NOTE, "reasons": []}
    found = [r for r in rows if r.get("found")]
    ratio, gp_total, apple_total = rival_ratio(rows)
    if collecting:
        return {**base, "tone": "collect", "word": "Collecting", "note": "",
                "headline": "Reading App Store ratings in every country.",
                "reasons": [f"{collecting['done']} of {collecting['total']} countries read so far. "
                            + COLLECTING_NEXT.get(collecting.get("state"), COLLECTING_NEXT["reading"])]}
    if not checked and ratio is None:
        return {**base, "tone": "wait", "word": "Looking", "note": "",
                "headline": "Looking for your App Store rivals on Google Play…"}
    if ratio is None:
        reason = (f"RespectASO looked for {len(rows)} of them there. Paste a link where you know one is there."
                  if rows else "Follow a few App Store rivals first.")
        return {**base, "tone": "none", "word": "Too early to say", "note": "",
                "headline": "None of your App Store rivals with ratings were found on Google Play.",
                "reasons": [reason]}
    largest = max(found, key=lambda r: r.get("installs_min") or 0)
    if on_play:
        return {**base, **_own_on_play(short, own, ratio, largest, downloads)}
    if ratio >= MORE:
        tone, word, headline = "good", "Worth it", "Apps like yours reach more people on Google Play than on the App Store."
    elif ratio >= FEWER:
        tone, word, headline = ("some", "Worth a look",
                                "Apps like yours reach fewer people on Google Play than on the App Store, but still many.")
    else:
        tone, word, headline = "low", "Small audience", "Apps like yours reach far fewer people on Google Play than on the App Store."
    reasons = [
        f"{len(found)} of your {len(rows)} App Store rivals {'is' if len(found) == 1 else 'are'} on Google Play"
        + (f", the largest with {largest['installs']} installs there." if largest.get("installs") else "."),
        f"There they have {times(ratio)} ratings as on the App Store ({gp_total:,} against {apple_total:,}).",
    ]
    if own.get("as_ratings"):
        reasons.append(f"At their rate, {short}'s {own['as_ratings']:,} App Store ratings would be about "
                       f"{_round(own['as_ratings'] * ratio):,} on Google Play.")
    return {**base, "tone": tone, "word": word, "headline": headline, "reasons": reasons}


def _own_on_play(short: str, own: dict, ratio: float, largest: dict, downloads: dict | None) -> dict:
    apple, gp = own.get("as_ratings"), own.get("gp_ratings")
    reasons = []
    behind = None
    if apple and gp is not None:
        mine = gp / apple
        behind = mine < ratio * BEHIND
        reasons.append(f"Your rivals have {times(ratio)} ratings on Google Play as on the App Store. "
                       f"{short} has {times(mine)}.")
    if downloads and downloads.get("total"):
        share = round(100 * downloads["play"] / downloads["total"])
        reasons.append(f"Google Play brought {share}% of {short}'s downloads in the last {downloads['days']} days "
                       f"({downloads['play']:,} of {downloads['total']:,}).")
    if largest.get("installs") and own.get("installs"):
        reasons.append(f"{largest['name']} has {largest['installs']} installs on Google Play, {short} {own['installs']}.")
    if behind is None and apple == 0:
        return {"tone": "none", "word": "Too early to say", "reasons": reasons,
                "headline": f"{short} has no App Store ratings yet to compare with."}
    if behind is None:
        return {"tone": "none", "word": "Too early to say", "reasons": reasons,
                "headline": f"{short}'s ratings on Google Play are not read yet."}
    if behind:
        return {"tone": "some", "word": "Worth more work", "reasons": reasons,
                "headline": f"{short} reaches fewer people on Google Play than its rivals do."}
    return {"tone": "good", "word": "Doing well", "reasons": reasons,
            "headline": f"{short} reaches as many people on Google Play as its rivals do, or more."}
