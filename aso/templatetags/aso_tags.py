import json
import re

from django import template
from django.templatetags.static import static
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

from aso import countries, icons as product_icons
from aso.services import compound_form
from aso.words import fold, fold_with_origin, origin_span, stands_alone, word_spans

register = template.Library()

# Minimum Apple week-over-week popularity move that renders a trend
# arrow. MUST match APPLE_TREND_MIN_DELTA in popularity-display.js
# (renderer-twin rule, guarded by test_scoring_consistency).
APPLE_TREND_MIN_DELTA = 3


@register.filter
def notice_dismissed(key):
    """Whether the notice named ``key`` was closed with its X (aso.ui_state)."""
    from ..ui_state import notice_dismissed as dismissed

    return dismissed(str(key or ""))


@register.filter(is_safe=True)
def to_json(value):
    """Serialize a Python value to a JSON string (safe for embedding in <script>)."""
    return mark_safe(json.dumps(value))


@register.filter
def ago(value):
    """"3 hours ago", or "just now" under a minute, where "0 minutes ago"
    read like a fault. The twin of TimeAgo.ago in static/js/time-ago.js,
    which redraws it inside <time data-time-ago> as time passes."""
    from django.utils import timezone
    from django.utils.timesince import timesince

    if not value:
        return ""
    if (timezone.now() - value).total_seconds() < 60:
        return "just now"
    return f"{timesince(value)} ago"


@register.filter(is_safe=True)
def trend_arrow(delta, metric="higher_better"):
    """Render a coloured ↑/↓ arrow for a delta value.

    Usage:
        {{ result.popularity_delta|trend_arrow }}           → green ↑ / red ↓
        {{ result.difficulty_delta|trend_arrow:"lower_better" }} → green ↓ / red ↑
        {{ result.rank_delta|trend_arrow }}                 → positive = improved
    """
    if delta is None:
        return ""
    try:
        delta = int(delta)
    except (TypeError, ValueError):
        return ""
    if delta == 0:
        return ""

    # Determine if the change is positive or negative
    if metric == "lower_better":
        is_good = delta < 0
    else:
        is_good = delta > 0

    color = "text-green-400" if is_good else "text-red-400"
    arrow = "↑" if delta > 0 else "↓"
    return mark_safe(
        f'<span class="{color} ml-1.5" title="Change since the check before">({arrow}{abs(delta)})</span>'
    )

@register.filter
def country_flag(code):
    """Return just the flag emoji for a 2-letter ISO code."""
    return countries.flag(code) if code else ""


@register.filter
def country_name(code):
    """Return just the country name for a 2-letter ISO code."""
    return countries.name(code) if code else ""


@register.filter
def get_tier(d, key):
    """Access a dict key safely. Usage: {{ tiers|get_tier:'top_5' }}"""
    if isinstance(d, dict):
        return d.get(key)
    return None


@register.filter
def format_number(value):
    """A count with comma separators, "0" when there is none
    (aso.scoring.fmt_count). Usage: {{ num|format_number }}"""
    from aso.scoring import fmt_count

    return fmt_count(value)


def _fmt_dl(n):
    """The table's download figure (aso.scoring.fmt_downloads), the twin of
    fmt() in static/js/ai-tabs-shared.js. See scoring-consistency.instructions.md."""
    from aso.scoring import fmt_downloads

    return fmt_downloads(n)


INFO_ICON_CLASS = "w-3.5 h-3.5 text-slate-400 cursor-help inline-block align-[-2px] shrink-0"
INFO_ICON_PATH = "M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"


@register.simple_tag(takes_context=True)
def remembered_countries(context, picker):
    """The countries a picker last held for this visitor, as JSON for the
    picker's data-remembered (aso/ui_memory.py). "[]" without a session."""
    from aso import ui_memory

    request = context.get("request")
    if request is None or not hasattr(request, "session"):
        return "[]"
    return json.dumps(ui_memory.remembered_countries(request, picker))


@register.simple_tag
def column_info(column, subject="new_app"):
    """The (i) beside a column heading, with what the column means
    (aso.column_tips). A click on it does not re-sort the table."""
    from aso.column_tips import column_tip

    return _info_icon(
        column_tip(column, subject),
        format_html(' data-column="{}" onclick="event.stopPropagation()"', column),
    )


def _info_icon(tip, extra=""):
    """The (i) icon with a hover tip (static/js/tooltip.js); ``extra`` is
    escaped markup for more attributes."""
    return format_html(
        '<svg class="{}" fill="none" stroke="currentColor" viewBox="0 0 24 24" data-tip="{}"{}>'
        '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="{}"/></svg>',
        INFO_ICON_CLASS, tip, extra, INFO_ICON_PATH,
    )


@register.simple_tag
def info_tip(text):
    """The (i) beside a card title, holding what the card's one line leaves
    out. Reachable by keyboard; the tip reads the same on focus."""
    return _info_icon(text, format_html(' tabindex="0" role="img" aria-label="{}"', text))


# The icons of the menus (the Help menu and the ⋯ menus), one set for all of
# them so no menu mixes styles: 24px outline paths drawn at 16px with a 1.75
# stroke, and the brand marks of X and GitHub filled. name: (path, filled)
MENU_ICONS = {
    "scores": ("M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 013 19.875v-6.75zM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V8.625zM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V4.125z", False),
    "whats_new": ("M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 00-2.456 2.456z", False),
    "install": ("M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3", False),
    "x": ("M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z", True),
    "github": ("M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12", True),
    "contact": ("M21.75 6.75v10.5a2.25 2.25 0 01-2.25 2.25h-15a2.25 2.25 0 01-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25m19.5 0v.243a2.25 2.25 0 01-1.07 1.916l-7.5 4.615a2.25 2.25 0 01-2.36 0L3.32 8.91a2.25 2.25 0 01-1.07-1.916V6.75", False),
    "refresh": ("M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99", False),
    "export": ("M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m.75 12l3 3m0 0l3-3m-3 3v-6m-1.5-9H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z", False),
    "guide": ("M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25", False),
    "delete": ("M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0", False),
    "copy": ("M15.75 17.25v3.375c0 .621-.504 1.125-1.125 1.125h-9.75a1.125 1.125 0 01-1.125-1.125V7.875c0-.621.504-1.125 1.125-1.125H6.75a9.06 9.06 0 011.5.124m7.5 10.376h3.375c.621 0 1.125-.504 1.125-1.125V11.25c0-4.46-3.243-8.161-7.5-8.876a9.06 9.06 0 00-1.5-.124H9.375c-.621 0-1.125.504-1.125 1.125v3.5m7.5 10.375H9.375a1.125 1.125 0 01-1.125-1.125v-9.25m12 6.625v-1.875a3.375 3.375 0 00-3.375-3.375h-1.5a1.125 1.125 0 01-1.125-1.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25", False),
    "save": ("M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3", False),
    "external": ("M7 17L17 7M8 7h9v9", False),
    "routine": ("M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 7.5v11.25m-18 0A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75m-18 0v-7.5A2.25 2.25 0 015.25 9h13.5A2.25 2.25 0 0121 11.25v7.5", False),
    "tonight": ("M21.752 15.002A9.72 9.72 0 0118 15.75c-5.385 0-9.75-4.365-9.75-9.75 0-1.33.266-2.597.748-3.752A9.753 9.753 0 003 11.25C3 16.635 7.365 21 12.75 21a9.753 9.753 0 009.002-5.998z", False),
}
_MENU_STROKE = 'fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"'


@register.simple_tag
def menu_icon(name):
    """A menu row's icon (.menu-icon), or the small arrow at the end of a row
    that opens another site (.menu-icon-external)."""
    path, filled = MENU_ICONS[name]
    paint = mark_safe('fill="currentColor"' if filled else _MENU_STROKE)   # both constants of this module
    css = "menu-icon-external" if name == "external" else "menu-icon"
    return format_html('<svg class="{}" viewBox="0 0 24 24" {} aria-hidden="true"><path d="{}"/></svg>', css, paint, path)


@register.simple_tag
def icon(name):
    """A keyword tag's or note's icon by its name (aso/icons.py), in the colour
    of the text beside it; nothing for a name it does not know."""
    return mark_safe(product_icons.svg(name))   # markup built from constants in aso/icons.py


@register.simple_tag
def picture(name, size, classes="", alt=""):
    """An image drawn `size` CSS px wide: AVIF, then WebP, then the PNG, each
    at 1x and 2x, from static/images/<name>-<px>.<ext> as scripts/build_images.py
    makes them. `classes` size the <img>; the <picture> around it is the
    layout's child (not display:contents, whose <source>s would each take a
    flex gap)."""
    def srcset(ext):
        return f"{static(f'images/{name}-{size}.{ext}')} 1x, {static(f'images/{name}-{size * 2}.{ext}')} 2x"

    return format_html(
        '<picture class="shrink-0"><source type="image/avif" srcset="{}"><source type="image/webp" srcset="{}">'
        '<img src="{}" srcset="{}" width="{}" height="{}" alt="{}" class="{}" decoding="async"></picture>',
        srcset("avif"), srcset("webp"), static(f"images/{name}-{size}.png"), srcset("png"), size, size, alt, classes)


OPPORTUNITY_SUBLINE_CLASS = "opp-subline block text-2xs font-normal text-slate-400 text-balance"


@register.simple_tag
def opportunity_subline(subject="new_app"):
    """The words under the Opportunity heading, naming whose score it is:
    "for a new app" (aso.column_tips.opportunity_subline). A page scored for
    one app replaces the text with the app's name."""
    from aso.column_tips import opportunity_subline as words

    return format_html('<span class="{}">{}</span>', OPPORTUNITY_SUBLINE_CLASS, words(subject))


@register.simple_tag
def download_cell(estimates, idx=0, total=0):
    """Render the Est. Downloads cell — rank #1 range with hover tooltip for #1/#5/#10.

    Server-side counterpart of formatDownloadCell() in static/js/ai-tabs-shared.js.
    Uses positions[0]/[4]/[9] (NOT tier averages) per
    scoring-consistency.instructions.md.

    `idx` (0-based row index) and `total` (row count) drive tooltip placement —
    top-half rows show the tooltip below to avoid clipping against the table
    header; bottom-half rows show it above. Mirrors the JS module.
    """
    if not isinstance(estimates, dict):
        return mark_safe('<span class="text-xs text-slate-400">—</span>')
    positions = estimates.get("positions") or []
    if len(positions) < 10:
        return mark_safe('<span class="text-xs text-slate-400">—</span>')
    show_below = total > 0 and idx < total / 2
    if estimates.get("below_threshold"):
        return _tiny_market_cell(show_below)
    p1, p5, p10 = positions[0], positions[4], positions[9]
    p1_lo, p1_hi = _fmt_dl(p1.get("downloads_low", 0)), _fmt_dl(p1.get("downloads_high", 0))
    p5_lo, p5_hi = _fmt_dl(p5.get("downloads_low", 0)), _fmt_dl(p5.get("downloads_high", 0))
    p10_lo, p10_hi = _fmt_dl(p10.get("downloads_low", 0)), _fmt_dl(p10.get("downloads_high", 0))
    pos_class = "top-full mt-2" if show_below else "bottom-full mb-2"
    return mark_safe(
        # Named group ("group/dl") scopes the hover to THIS cell only. A plain
        # "group" would also respond to the parent <tr class="... group">, making
        # the tooltip appear on row-hover instead of cell-hover.
        '<div class="group/dl relative inline-block">'
        '<span class="text-sm text-slate-300 cursor-help border-b border-dotted border-slate-600">'
        f'{p1_lo}-{p1_hi}<span class="text-slate-400">/day</span></span>'
        f'<div class="hidden group-hover/dl:block absolute z-20 {pos_class} left-1/2 -translate-x-1/2 w-48 bg-slate-800 border border-white/10 rounded-lg p-3 shadow-xl text-left">'
        '<p class="text-xs text-slate-400 mb-2 font-medium">Est. daily downloads</p>'
        '<div class="space-y-1.5">'
        f'<div class="flex justify-between text-xs"><span class="text-emerald-400">Rank #1</span><span class="text-slate-300">{p1_lo}-{p1_hi}</span></div>'
        f'<div class="flex justify-between text-xs"><span class="text-amber-400">Rank #5</span><span class="text-slate-300">{p5_lo}-{p5_hi}</span></div>'
        f'<div class="flex justify-between text-xs"><span class="text-slate-400">Rank #10</span><span class="text-slate-300">{p10_lo}-{p10_hi}</span></div>'
        '</div>'
        f'{_derived_market_note(estimates)}'
        '</div></div>'
    )


DERIVED_MARKET_NOTE = (
    "Market size for this storefront is derived from population and iOS share, not measured. Treat the range as indicative."
)

TINY_MARKET_TEXT = "Under 1 search a day"
TINY_MARKET_NOTE = (
    "This storefront sees under one search a day for this keyword, so there is no download range worth quoting."
)


def _derived_market_note(estimates) -> str:
    """Twin of derivedMarketNote() in static/js/ai-tabs-shared.js."""
    if estimates.get("market_source") != "derived":
        return ""
    return (
        '<p class="text-2xs text-slate-400 leading-snug mt-2 pt-2 '
        'border-t border-white/5">' + DERIVED_MARKET_NOTE + '</p>'
    )


def _tiny_market_cell(show_below: bool) -> str:
    """Twin of tinyMarketCell() in static/js/ai-tabs-shared.js.

    A storefront this small sees under one search a day for the keyword, so a
    range of zeros would read as a bug. Say the real thing instead.
    """
    pos_class = "top-full mt-2" if show_below else "bottom-full mb-2"
    return mark_safe(
        '<div class="group/dl relative inline-block">'
        '<span class="text-xs text-slate-400 cursor-help border-b border-dotted '
        'border-slate-600">' + TINY_MARKET_TEXT + '</span>'
        f'<div class="hidden group-hover/dl:block absolute z-20 {pos_class} '
        'left-1/2 -translate-x-1/2 w-52 bg-slate-800 border border-white/10 '
        'rounded-lg p-3 shadow-xl text-left">'
        '<p class="text-2xs text-slate-300 leading-snug">'
        + TINY_MARKET_NOTE + '</p>'
        '</div></div>'
    )


# Badge chip classes - MUST match BADGES in popularity-display.js (twin
# rule). EST* is deliberately as quiet as EST: fallback is the NORMAL case
# for long-tail keywords under the Apple source, not a warning; blue ASA
# is the scannable "official value" signal.
_BADGE_EST_CLS = "bg-slate-700/40 text-slate-300 border border-white/10"
_BADGE_ASA_CLS = "bg-sky-900/40 text-sky-300 border border-sky-500/30"


def _badge_popover(badge_cls, label, heading, paragraphs, note="",
                   idx=0, total=0, trigger_html=None):
    """Source badge + hover popover. Mirror of badgeHtml() in the JS twin.

    `idx`/`total` flip the popover below for top-half rows (avoids
    clipping against the table header) and above otherwise - same rule
    as download_cell.
    """
    show_below = total > 0 and idx < total / 2
    pos = "top-full mt-2" if show_below else "bottom-full mb-2"
    paras = "".join(
        f'<p class="text-2xs leading-relaxed text-slate-300'
        f'{" mt-1.5" if i else ""}">{escape(p)}</p>'
        for i, p in enumerate(paragraphs)
    )
    note_html = (
        '<p class="text-2xs leading-relaxed text-slate-400 mt-2 pt-1.5 '
        f'border-t border-white/5">{escape(note)}</p>'
        if note
        else ""
    )
    trigger = trigger_html or (
        '<span class="text-2xs font-semibold rounded '
        f'px-0.5 py-px {badge_cls} cursor-help">{label}</span>'
    )
    return (
        '<span class="group/pop relative inline-flex">'
        f'{trigger}'
        f'<div class="hidden group-hover/pop:block absolute z-20 {pos} '
        'left-1/2 -translate-x-1/2 w-64 bg-slate-800 border border-white/10 '
        'rounded-lg p-3 shadow-xl text-left font-normal '
        'whitespace-normal">'
        '<p class="text-xs text-slate-400 mb-1.5 font-medium">'
        f'{escape(heading)}</p>'
        f"{paras}{note_html}"
        "</div></span>"
    )


def _popularity_badge(internal, apple, source, is_fallback, cap, genre,
                      apple_configured, idx=0, total=0, number_html=None, active="internal",
                      reason=""):
    """Badge + popover for a resolved popularity row. Mirror of
    resolveTip() in the JS twin - same cases, same copy. ``reason`` (why a
    keyword has the lowest popularity) opens the popover, as withReason()
    does in the twin.

    A row from the source the column header names (``active``) shows no
    badge: ``number_html`` itself opens the popover (isPlain() in the twin,
    KEYWORDS_PAGE_PLAN.md M1.5). EST* and a row from the other source keep
    their badge.
    """
    def _with_reason(cls, label, heading, paragraphs, **kwargs):
        return _badge_popover(cls, label, heading, ([reason] if reason else []) + list(paragraphs), **kwargs)

    if is_fallback:
        if cap is None:
            return _with_reason(
                _BADGE_EST_CLS, "EST*", "No Apple data for this storefront",
                [("Apple publishes no search-popularity data for this "
                  "storefront, so RespectASO's estimate powers the score "
                  "directly.")],
                idx=idx, total=total,
            )
        where = f"the {genre} category" if genre else "its category"
        absent_para = (
            "This keyword is not among Apple's most-searched terms for "
            f"{where} here this week."
        )
        if internal is not None and internal > cap:
            return _with_reason(
                _BADGE_EST_CLS, "EST*", "Not in Apple's top terms: capped",
                [absent_para,
                 (f"RespectASO's estimate of {internal} is scored as {cap}, "
                  f"below Apple's lowest reported value there ({cap + 1}).")],
                idx=idx, total=total,
            )
        est_ref = f" ({internal})" if internal is not None else ""
        return _with_reason(
            _BADGE_EST_CLS, "EST*", "Not in Apple's top terms",
            [absent_para,
             (f"RespectASO's estimate{est_ref} already sits below Apple's "
              f"lowest reported value there ({cap + 1}), so it powers the "
              "score unchanged.")],
            idx=idx, total=total,
        )
    if source == "apple":
        note = (
            f"RespectASO estimate for comparison: {internal}"
            if internal is not None else ""
        )
        return _with_reason(
            _BADGE_ASA_CLS, "ASA", "Apple Ads popularity",
            [("Apple's official search popularity for this storefront, "
              "updated weekly: the active source powering your scores.")],
            note=note, idx=idx, total=total,
            trigger_html=number_html if active == "apple" else None,
        )
    if apple is not None:
        note = f"Apple's official value for comparison: {apple}"
    elif apple_configured:
        note = ("Not among Apple's top terms in this storefront: Apple "
                "reports no value.")
    else:
        note = ""
    return _with_reason(
        _BADGE_EST_CLS, "EST", "RespectASO estimate",
        [("RespectASO's own estimate, calibrated to Apple's official 1-100 "
          "popularity scale, the active source powering your scores.")],
        note=note, idx=idx, total=total,
        trigger_html=number_html if active != "apple" else None,
    )


@register.simple_tag
def popularity_cell(result, extra_html="", idx=0, total=0):
    """Render the popularity cell for a SearchResult row.

    Server-side counterpart of formatPopularityCell() in
    static/js/popularity-display.js - the two MUST stay visually identical
    (guarded by test_scoring_consistency).

    ONE number per cell: the effective value (feeds all calculations) +
    a source badge (EST / ASA / EST* fallback). Everything else lives in
    the badge's hover popover: what the source is, the other source's
    value for comparison, and on fallback rows the full cap story with
    the row's own numbers (raw estimate, cap, category floor) - the cap
    is explained, never hidden, but no longer competes with the score in
    the table.

    When the view attached `apple_trend` (Apple's week-over-week
    popularity delta, see views._attach_apple_trends), an arrow renders
    for moves of APPLE_TREND_MIN_DELTA or more - identical thresholds
    and glyphs to the JS twin.

    `extra_html` appends inline content without breaking the layout.
    `idx`/`total` (0-based row index, row count) flip the popover away
    from the nearest table edge - pass them in loops.
    """
    from ..apple_ads.genres import genre_label
    from ..apple_ads.storage import load_apple_settings
    from ..column_tips import UNSEARCHED_TIP
    from ..popularity import absent_cap

    effective = result.effective_popularity
    internal = result.popularity_score
    apple = result.apple_popularity_score
    source = result.popularity_source_used
    is_fallback = result.popularity_is_fallback
    apple_settings = load_apple_settings()
    apple_configured = bool(apple_settings["apple_ads"]["tested_ok"])
    active = "apple" if apple_settings["popularity_source"] == "apple" else "internal"
    inferred_genre = getattr(result, "inferred_genre", "") or ""
    cap = (
        absent_cap(result.country, inferred_genre) if is_fallback else None
    )

    trend = getattr(result, "apple_trend", None)
    if trend is not None and abs(trend) >= APPLE_TREND_MIN_DELTA:
        arrow = "▲" if trend > 0 else "▼"
        tone = "text-emerald-400" if trend > 0 else "text-red-400"
        extra_html = (
            f'<span class="text-2xs {tone} cursor-help" '
            f'title="Apple popularity vs previous week: {trend:+d}">'
            f"{arrow}</span>" + (extra_html or "")
        )

    try:
        idx, total = int(idx), int(total)
    except (TypeError, ValueError):
        idx, total = 0, 0
    effective_txt = str(effective) if effective is not None else "—"
    plain_number = f'<span class="text-sm font-semibold text-purple-400 cursor-help">{effective_txt}</span>'
    resolution = result.popularity_resolution() if hasattr(result, "popularity_resolution") else None
    badge = _popularity_badge(
        internal, apple, source, is_fallback, cap,
        genre_label(inferred_genre), apple_configured, idx=idx, total=total,
        number_html=plain_number, active=active,
        reason=UNSEARCHED_TIP if resolution is not None and resolution.unsearched else "",
    )
    # The number opens the popover itself on a row from the header's source;
    # otherwise it stands beside its badge.
    number = "" if plain_number in badge else f'<span class="text-sm font-semibold text-purple-400">{effective_txt}</span>'
    return mark_safe(
        '<div class="leading-tight inline-block text-center">'
        '<span class="inline-flex items-center justify-center gap-1.5">'
        f'{number}{badge}{extra_html}'
        "</span>"
        "</div>"
    )


@register.filter
def download_sort_value(estimates):
    """Return positions[0].downloads_high as the sort key (rank #1 high estimate).

    Per scoring-consistency.instructions.md: download sorts must use
    positions[0].downloads_high, NEVER tier averages.
    Returns -1 when data is missing so those rows fall to the bottom on desc sort.
    """
    if not isinstance(estimates, dict):
        return -1
    positions = estimates.get("positions") or []
    if not positions:
        return -1
    try:
        return float(positions[0].get("downloads_high", -1))
    except (TypeError, ValueError):
        return -1


@register.filter
def dl_interval_from(low, high):
    """Render a two-arg interval. Usage: ``{{ low|dl_interval_from:high }}``.

    Lets templates render a [low, high] without us packing every interval
    into a dict in the view. Returns '—' when both ends are zero.
    """
    from aso.dashboard_summary import format_interval

    return format_interval(low, high)


@register.filter
def pct_of(part, whole):
    """Return part/whole as an integer percentage (clamped 0-100). Safe for div-by-zero."""
    try:
        whole = float(whole)
        if whole <= 0:
            return 0
        pct = round(float(part) / whole * 100)
        return max(0, min(100, pct))
    except (TypeError, ValueError):
        return 0


@register.filter
def get_item(d, key):
    """Look up a dict key from a template. Usage: {{ mydict|get_item:'foo' }}."""
    if isinstance(d, dict):
        return d.get(key)
    return None


@register.filter
def format_release_date(value):
    """Format an ISO release date string to 'Mon YYYY'. Usage: {{ date_str|format_release_date }}"""
    if not value:
        return "\u2014"
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(str(value))
        return dt.strftime("%b %Y")
    except (ValueError, TypeError):
        return str(value)[:10]


# Highlight tiers shared with static/js/keyword-highlight.js. The two
# renderers MUST emit identical HTML (aso/tests/test_keyword_highlight.py
# runs the JS under node and compares the output).
_HL_CLS_EXACT = "bg-green-500/25 text-green-300 rounded px-0.5"
_HL_CLS_ALL = "bg-amber-500/25 text-amber-300 rounded px-0.5"
_HL_CLS_PART = "bg-slate-400/20 text-slate-300 rounded px-0.5"


def _compound_span(folded, compound):
    """(start, end) of the keyword's run-together form where it starts a
    word of the folded title ("ScrollLess" for "scroll less"), or None."""
    if not compound:
        return None
    for start, end in word_spans(folded):
        if folded[start:end].startswith(compound):
            return (start, start + len(compound))
    return None


def _render_marks(title, spans, cls):
    """Wrap each span in a <mark>. Touching spans are merged into ONE mark,
    so a run-together word ("ScrollLess") is never drawn as two padded
    chips that read like two words."""
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts = []
    pos = 0
    for start, end in merged:
        parts.append(escape(title[pos:start]))
        parts.append(f'<mark class="{cls}">{escape(title[start:end])}</mark>')
        pos = end
    parts.append(escape(title[pos:]))
    return mark_safe("".join(parts))


@register.filter(needs_autoescape=True, is_safe=True)
def highlight_keyword(title, keyword, autoescape=True):
    """Highlight keyword words in an app title with 3-tier colour coding.

    Tier 1 (green)  - exact phrase in the title, or its run-together
                      spelling ("ScrollLess" for "scroll less").
    Tier 2 (amber)  - all words present but not as the exact phrase.
    Tier 3 (slate)  - only some keyword words appear.

    Client-side twin: highlightKeyword() in static/js/keyword-highlight.js.

    Usage: {{ comp.trackName|highlight_keyword:result.keyword.keyword }}
    """
    if not title:
        return ""
    title_str = str(title)
    if not keyword:
        return escape(title_str)
    words = [w for w in str(keyword).strip().split() if w]
    if not words:
        return escape(title_str)

    # Matched as names are matched everywhere (aso.words.has_phrase): as
    # spelled, inside a word too, and accents aside only as whole words;
    # the marks drawn on the letters as written.
    folded, origin = fold_with_origin(title_str)

    def found(typed):
        spans = []
        for m in re.finditer(re.escape(fold(typed)), folded):
            start, end = origin_span(title_str, origin, *m.span())
            if title_str[start:end].lower() == typed.lower() or stands_alone(folded, *m.span()):
                spans.append((start, end))
        return spans

    if len(words) > 1:
        spans = found(" ".join(words))
        if spans:
            return _render_marks(title_str, spans, _HL_CLS_EXACT)

    compound = _compound_span(folded, compound_form([fold(w) for w in words]))
    if compound:
        return _render_marks(title_str, [origin_span(title_str, origin, *compound)], _HL_CLS_EXACT)

    per_word = [found(w) for w in words]
    spans = [span for word_spans_ in per_word for span in word_spans_]
    if not spans:
        return escape(title_str)
    present = sum(1 for word_spans_ in per_word if word_spans_)
    if len(words) == 1:
        cls = _HL_CLS_EXACT
    elif present == len(words):
        cls = _HL_CLS_ALL
    else:
        cls = _HL_CLS_PART
    return _render_marks(title_str, spans, cls)


@register.simple_tag
def storefront_count():
    """How many App Store storefronts RespectASO supports.

    A tag rather than a number in the copy: the list is probed against Apple
    (manage.py probe_storefronts) and the pages must follow it. The app used
    to say "30" in nine places.
    """
    return len(countries.CODES)


@register.simple_tag
def apple_coverage_sentence():
    """One sentence on where Apple reports search popularity.

    Honest about not knowing: until the coverage probe has run on this
    install, the app says Apple does not operate everywhere without putting a
    number on it, because a number nobody measured is worse than none.
    """
    total = len(countries.CODES)
    covered = len(countries.APPLE_ADS_STOREFRONTS & countries.CODES)
    if not covered:
        return (
            "Apple Ads does not operate in every storefront. Where it does "
            "not, RespectASO's estimate powers the score unchanged and the "
            "value is marked EST."
        )
    return (
        f"Apple Ads operates in {covered} of the {total} storefronts "
        "RespectASO supports. The others use the estimate unchanged."
    )


@register.simple_tag
def scored_for_note(reason=""):
    """Whose opportunity a keyword table shows, for the surfaces that score
    without an app of yours: "competitor" (the AI Competitor tab analyses
    someone else's app) or anything else for "not tied to one of your apps".
    Composed by aso.scoring.scored_for, like every other surface."""
    from aso.scoring import scored_for

    return scored_for(reason="competitor" if reason == "competitor" else None)



@register.filter
def app_short(name):
    """An app's name as a sentence uses it: "Pausely: Reduce Screen Time"
    reads "Pausely" (aso.scoring.sentence_app_name)."""
    from ..scoring import sentence_app_name

    return sentence_app_name(name)


@register.filter
def change_text(value, kind: str = ""):
    """A period change as "+18%" or "-7%" ("+1.2 pts" for a conversion
    change, kind "points"); nothing when there is no earlier period."""
    if value is None:
        return ""
    value = float(value)
    if kind == "points":
        return "No change" if abs(value) < 0.0005 else f"{value * 100:+.1f} pts"
    return f"{value * 100:+.0f}%"


@register.filter
def change_tone(value):
    """The colour class of a change: up green, down red, flat grey."""
    if value is None or abs(float(value)) < 0.005:
        return "text-slate-400"
    return "text-emerald-300" if float(value) > 0 else "text-red-300"


@register.inclusion_tag("aso/partials/add_app_dialog.html", takes_context=True)
def add_app_dialog(context):
    """The one Add an app dialog (aso/add_app.py), drawn once by base.html for
    every page; any [data-add-app] opens it (static/js/add-app.js). The
    account's apps come from the Pro build; a failure there leaves the
    dialog with search and manual add, never breaks the page."""
    import logging

    from aso import add_app
    from aso.forms import AppForm

    try:
        account = add_app.account_section()
    except Exception:           # an error page draws this dialog too
        logging.getLogger(__name__).exception("The Add an app dialog could not read the account's apps")
        account = None
    return {"account": account, "form": AppForm(prefix="add-app"), "csrf_token": context.get("csrf_token", "")}
