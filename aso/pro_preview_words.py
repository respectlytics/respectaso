"""The words every Pro preview uses to sell Pro, in one place
(docs/development/PRO_PREVIEWS_PLAN.md, UI_REDESIGN_PLAN.md 11.3).

Six previews (AI Researcher, AI Competitor, ASO Simulator, Top Terms,
Rival Tracker, Store) show the real page with sample results; each says the same
thing in the same words: what the feature does for the user's app, that this
is a preview with sample data, and two clear buttons; the one that buys or
renews Pro is the app's one Pro button (btn-pro). No price and no list
of Pro's features (they change; the website's pricing page has the price).

Free-tier module: no aso_pro imports.
"""

from .links import PRICING_URL, PRO_PAGE_URL, RENEW_URL

STATE_FREE = "free"                # the free edition: Pro needs the Mac app
STATE_UNLICENSED = "unlicensed"    # the Mac app without a license key
STATE_EXPIRED = "expired"          # the license has ended
STATE_SETUP_AI = "setup_ai"        # Pro, with no AI chosen yet and nothing run: the sample, and where to choose one


HEADLINES = {
    "researcher": "See the best App Store keywords in any niche, and a title that targets them",
    "competitor": "See which of a rival's App Store keywords your app can win",
    "simulator": "Know what a new App Store title will bring before you ship it",
    "top_terms": "See what people search for on the App Store this week",
    "google_play": "See how your App Store rivals do on Google Play",
    "rival_tracker": "Know the day a rival passes you on the App Store",
    "store": "Get found in more searches on the App Store, and see what each change did",
    "apps": "See each app's downloads, proceeds and what to do next",
}

# Settings pages that set up something only Pro uses: what it gives, and one line
# for the state it is in (ready: connected or chosen; else not yet).
SETTINGS = {
    "asc": ("See your sales, reviews and store drafts from App Store Connect",
            "Connected. RespectASO Pro shows the results in Apps and Store.",
            "RespectASO Pro uses this connection in Apps and Store."),
    "play": ("See your installs, reviews and store drafts from Google Play",
             "Connected. RespectASO Pro shows the results in Apps and Store.",
             "RespectASO Pro uses this connection in Apps and Store."),
    "ai": ("Let your AI find keywords and draft your store page",
           "Your AI is set up. RespectASO Pro puts it to work.",
           "RespectASO Pro uses the AI you choose here."),
    # MCP: nothing tells the app whether an assistant was set up, so it keeps the quiet line.
    "mcp": ("Ask your assistant to research and draft for you",
            "Your assistant's tools answer with RespectASO Pro.",
            "Your assistant's tools answer with RespectASO Pro."),
}

# The feature's demo on The Creator Behind (only the AI tools have one).
VIDEOS = {
    "researcher": "https://www.youtube.com/watch?v=b-CjlO0w1fw",
    "competitor": "https://www.youtube.com/watch?v=8G7kVR2b2rY",
    "simulator": "https://www.youtube.com/watch?v=EgRptlzCrzU",
}


def buying_state() -> str:
    """free in the free edition; expired or unlicensed in the Mac app."""
    from django.apps import apps as django_apps

    from .pro_access import license_expired

    if not django_apps.is_installed("aso_pro"):
        return STATE_FREE
    return STATE_EXPIRED if license_expired() else STATE_UNLICENSED


def settings_cta(page: str, *, ready: bool, license_url: str | None = None) -> dict | None:
    """How a settings page that sets up something only Pro uses offers Pro, or None with
    Pro: once it is set up (``ready``), the buy band of every Pro preview (``band``);
    before, one quiet line with the license key link, so nothing stands between a
    person and the connection they came to make. The line is about this page's own
    state, never "sample data": a settings page shows no sample."""
    from .pro_access import has_pro_license

    if has_pro_license():
        return None
    state = buying_state()
    headline, ready_body, not_ready_body = SETTINGS[page]
    words = cta("apps", state, license_url)
    if state == STATE_EXPIRED:
        body = "Your Pro license has ended. Renew to use this again."
    else:
        body = ready_body if ready else not_ready_body
    return {**words, "headline": headline, "body": body, "video_url": "", "band": ready}


def cta(feature: str, state: str, license_url: str | None = None, *, needs_apple: bool = False,
        setup_url: str | None = None) -> dict:
    """The hero, the buttons and the line over the locked table, for one
    feature in one buying state. ``needs_apple``: the feature also needs a
    free Apple Ads connection (Top Terms), which the line says. STATE_SETUP_AI
    (Pro, no AI chosen yet) leads to ``setup_url``, the AI settings, in the
    sky of every other connection a sample asks for (owner, 2026-12-19)."""
    extra = " and a free Apple Ads connection" if needs_apple else ""
    common = {"headline": HEADLINES[feature], "video_url": VIDEOS.get(feature, "")}
    if state == STATE_SETUP_AI:
        return {
            **common,
            "body": "A sample result. Choose an AI once to get your own results here.",
            "primary_label": "Set up AI…", "primary_url": setup_url or "",
            "primary_external": False, "primary_tone": "sky",
            "secondary_label": "", "secondary_url": "",
            "table_line": "Choose an AI to get your own results here.",
        }
    if state == STATE_FREE:
        return {
            **common,
            "body": "A preview with sample data. Pro runs in the RespectASO Mac app.",
            "primary_label": "Get Pro for Mac", "primary_url": PRO_PAGE_URL,
            "primary_external": True, "primary_tone": "pro",
            "secondary_label": "", "secondary_url": "",
            "table_line": "Unlock the real results with Pro for Mac.",
        }
    if state == STATE_EXPIRED:
        return {
            **common,
            "body": "Your Pro license has ended. Renew to see your real results again.",
            "primary_label": "Renew Pro", "primary_url": RENEW_URL,
            "primary_external": True, "primary_tone": "renew",
            "secondary_label": "I renewed: refresh my key", "secondary_url": license_url or "",
            "table_line": "Renew Pro to unlock your real results again.",
        }
    return {
        **common,
        "body": f"A preview with sample data. Pro{extra} shows the real results for your apps.",
        "primary_label": "Get RespectASO Pro", "primary_url": PRICING_URL,
        "primary_external": True, "primary_tone": "pro",
        "secondary_label": "I have a license key", "secondary_url": license_url or "",
        "table_line": "Unlock the real results with RespectASO Pro.",
    }
