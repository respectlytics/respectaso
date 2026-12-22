"""The Mac app's native services, for Django code that runs in every edition.

The Mac app registers a backend at startup: desktop/main.py hands over the
object desktop/mac_integration.py builds. Docker, runserver, the MCP server
and the test suite never register one, so every function here has a safe
answer without it: nothing is shown, nothing is sent, and nothing raises.

The rules behind what the Mac app says and does live here as plain Python,
so they are tested on any machine: which login item state a macOS status
means, whether to ask the login question, and the words of every native
alert and menu item. desktop/mac_integration.py is only the Cocoa glue that
calls them.

Ships in the free-tier aso app: it must not import AppKit, aso_pro or
licensing.
"""

from __future__ import annotations

import logging
import os
import plistlib
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

PERMISSIONS = ("granted", "denied", "not_determined", "unavailable")

LOGIN_ITEM_STATES = (
    "enabled",  # macOS opens RespectASO at login
    "disabled",  # it does not, and turning it on is possible
    "requires_approval",  # registered, waiting for the user in System Settings
    "not_in_applications",  # running from the disk image, Downloads or elsewhere
    "needs_newer_macos",  # macOS 12 has no SMAppService
    "unavailable",  # not the installed app: a source run, Docker, the tests
)

MIN_LOGIN_ITEM_MACOS = 13

# System Settings at Notifications. From macOS 13 an app's own entry opens by
# its bundle identifier; older macOS, or an app without one, gets the list.
NOTIFICATION_SETTINGS = "x-apple.systempreferences:com.apple.preference.notifications"
APP_NOTIFICATION_SETTINGS = "x-apple.systempreferences:com.apple.Notifications-Settings.extension?id={}"
MIN_APP_NOTIFICATION_SETTINGS_MACOS = 13

# SMAppService.Status raw values. 0 (not registered) and 3 (not found) both
# mean "off": an app that never registered reads 3 on macOS 26 (spike of
# 2026-09-30), and registering from there works.
_SM_ENABLED = 1
_SM_REQUIRES_APPROVAL = 2

# UNAuthorizationStatus raw values.
_UN_NOT_DETERMINED = 0
_UN_DENIED = 1
_UN_GRANTED = (2, 3, 4)  # authorized, provisional, ephemeral

# Every sentence the Mac app shows natively: its alerts and its menu bar
# menu. Kept here so the no-dash rule reads them on any machine
# (aso/tests/test_desktop_bridge.py).
COPY = {
    "first_close_title": "RespectASO is still running in the menu bar",
    "first_close_text": (
        "Closing the window does not stop it, so your tracked keywords keep "
        "refreshing once a day. Click the chart icon in the menu bar to open "
        "RespectASO again or to quit it."
    ),
    "first_close_button": "OK",
    "login_question_title": "Open RespectASO when you log in?",
    "login_question_text": (
        "Your tracked keywords refresh once a day while RespectASO runs. "
        "At login it opens quietly in the menu bar; change this any time in "
        "Settings → Mac App."
    ),
    "login_question_yes": "Open at Login",
    "login_question_no": "Not Now",
    "approval_title": "Approve RespectASO in System Settings",
    "approval_text": (
        "macOS asks you to confirm new login items. In the window that opens, "
        "turn on RespectASO under Open at Login."
    ),
    "approval_open": "Open Login Items",
    "approval_later": "Later",
    "failed_title": "RespectASO could not be added to your login items",
    "failed_text": (
        "Try again in Settings → Mac App. You can also add it yourself in "
        "System Settings → General → Login Items."
    ),
    "failed_button": "OK",
    "menu_open": "Open RespectASO",
    "menu_refresh": "Update All Tracked Keywords",
    "menu_quit": "Quit RespectASO",
    "selftest_title": "RespectASO notifications work",
    "selftest_body": "This is the test notification you asked for.",
    # The window's loading page (aso/templates/loading_standalone.html) and
    # the menu bar's line while the data is being prepared.
    "starting_title": "Getting your data ready",
    "starting_hint": "RespectASO opens by itself when it is ready.",
    "start_failed_title": "RespectASO could not start",
    "start_failed_text": (
        "Quit it from the menu bar and open it again. If it still does not "
        "start, send these two things to"
    ),
    "start_failed_details": "These details",
    "start_failed_copy": "Copy",
    "start_failed_copied": "Copied",
    "start_failed_logfile": "Your log file",
    "start_failed_log": "Show in Finder",
    "start_failed_email": "Email us",
    "start_failed_note": "Opens an email with the details filled in. Drag the log file into it before you send it.",
    "menu_starting": "Getting your data ready…",
    "menu_start_failed": "RespectASO could not start",
}

# The Mac app's start (desktop/main.py): the window opens at once on its
# loading page and the database is prepared behind it. Until the data is
# ready nothing on the main thread may read the database: the one-time
# rewrite after an update holds it for seconds, and the menu bar would
# freeze. Every other process (Docker, the MCP server, tests) is ready from
# the start.
STARTING, READY, FAILED = "starting", "ready", "failed"
_startup = {"state": READY}


def start_failed_details(version: str, macos: str, error: str) -> str:
    """The details a failed start asks the user to send: shown on the screen
    with a Copy button and filled into the Email us message."""
    return (
        f"RespectASO version: {version}\n"
        f"macOS version: {macos}\n"
        f"What went wrong: {error}"
    )


def start_failed_mail(details: str) -> str:
    """The mailto: link of the failed start's Email us button: our address, a
    subject, and a body holding the details; the user adds the log file."""
    from urllib.parse import quote, urlencode

    from .links import CONTACT_EMAIL

    body = (
        "RespectASO could not start on my Mac.\n\n"
        f"{details}\n\n"
        "My log file, respectaso.log, is attached."
    )
    query = urlencode({"subject": COPY["start_failed_title"], "body": body}, quote_via=quote)
    return f"mailto:{CONTACT_EMAIL}?{query}"


def startup_state() -> str:
    return _startup["state"]


def set_startup_state(state: str) -> None:
    if state not in (STARTING, READY, FAILED):
        raise ValueError(f"Unknown startup state: {state}")
    _startup["state"] = state


# ── A newer version installed over the running one ──────────────────────
# Closing the window keeps RespectASO running in the menu bar, so an update
# is often installed while the old version still runs. Until 3.4.3 that old
# copy kept going: opening the new one only brought the old one forward, and
# its bar offered the update just installed. Two locks now: a newer copy that
# starts asks an older running one to quit (desktop/main.py), and a running
# copy that finds a newer one installed over it starts that one when it is
# opened or when Restart is clicked in its bar (aso/update_check.py).


def version_key(version) -> tuple | None:
    """(3, 5, 0, 0) for "3.5", "3.5.0" and "v3.5.0", so versions written with fewer numbers compare
    equal; None when it is not a version of one to four numbers. The one comparison of the update
    bar, the "was updated" notice and the hand-over between copies."""
    try:
        parts = [int(x) for x in str(version).strip().lstrip("v").split(".")]
    except ValueError:
        return None
    return tuple(parts + [0] * (4 - len(parts))) if 1 <= len(parts) <= 4 else None


def is_older(theirs: str, ours: str) -> bool:
    """True when version ``theirs`` is older than ``ours``. An empty
    ``theirs`` is older (a lock written before versions were written in it);
    when ``ours`` is unknown, nothing is."""
    mine = version_key(ours)
    if mine is None:
        return False
    if not theirs:
        return True
    key = version_key(theirs)
    return key is not None and key < mine


def running_bundle() -> Path | None:
    """The .app this process runs from; None in a source run, Docker or tests."""
    if not getattr(sys, "frozen", False):
        return None
    bundle = Path(sys.executable).resolve().parent.parent.parent
    return bundle if bundle.suffix == ".app" else None


def bundle_version(bundle: Path | None) -> str:
    """The version the bundle's Info.plist names on disk now, read afresh each
    time, so it is the installed version even after an update replaced the
    bundle under the running process; "" when it cannot be read."""
    if bundle is None:
        return ""
    try:
        with open(bundle / "Contents" / "Info.plist", "rb") as f:
            return str(plistlib.load(f).get("CFBundleShortVersionString") or "")
    except (OSError, ValueError, plistlib.InvalidFileException):
        return ""


def newer_installed(running_version: str) -> str:
    """The version installed over this running copy when it is newer, else ""."""
    installed = bundle_version(running_bundle())
    return installed if installed and is_older(running_version, installed) else ""


def open_installed() -> bool:
    """Start the copy installed over this one, which asks this one to quit and
    takes its place (desktop/main.py hand_over_to_running_instance)."""
    bundle = running_bundle()
    if bundle is None:
        return False
    command = ["/usr/bin/open", "-n"]
    trial = os.environ.get("RESPECTASO_DATA_DIR", "").strip()
    if trial:  # a trial or check copy (desktop/main.py get_data_dir): the new one keeps its folder
        command += ["--env", f"RESPECTASO_DATA_DIR={trial}"]
    try:
        subprocess.Popen([*command, str(bundle)])
    except OSError:
        logger.exception("Could not start the installed RespectASO")
        return False
    return True


_backend = {"current": None}


def register_backend(backend) -> None:
    """Called once by desktop/main.py, before the window opens."""
    _backend["current"] = backend


def unregister_backend() -> None:
    """For tests: back to the answers of a process without the Mac app."""
    _backend["current"] = None


def is_desktop_app() -> bool:
    """True only inside the running Mac app."""
    return _backend["current"] is not None


def _call(method: str, default, *args):
    backend = _backend["current"]
    if backend is None:
        return default
    try:
        return getattr(backend, method)(*args)
    except Exception:
        logger.exception("The Mac app could not %s", method.replace("_", " "))
        return default


def safe_path(path: str) -> bool:
    """A path of this app that is safe to hand to the window: it starts with
    one slash and holds only letters, digits and - _ / ? = & . characters."""
    import re

    return bool(re.fullmatch(r"/(?!/)[A-Za-z0-9_\-/?=&.]*", path or ""))


def send_notification(title: str, body: str, path: str = "") -> bool:
    """Show a macOS notification. ``path`` is the page a click opens ("" keeps
    the page shown). True when macOS took it; False without the Mac app or
    without the user's permission."""
    return bool(_call("send_notification", False, title, body, path if safe_path(path) else ""))


def notification_permission() -> str:
    """One of PERMISSIONS: "unavailable" without the Mac app."""
    value = _call("notification_permission", "unavailable")
    return value if value in PERMISSIONS else "unavailable"


def request_notification_permission() -> None:
    """Ask macOS to show its permission question (once per install; after
    that macOS answers from the user's choice without asking)."""
    _call("request_notification_permission", None)


def login_item_state() -> str:
    """One of LOGIN_ITEM_STATES, read from macOS every time, never stored."""
    value = _call("login_item_state", "unavailable")
    return value if value in LOGIN_ITEM_STATES else "unavailable"


def set_login_item(enabled: bool) -> str:
    """Turn opening at login on or off; returns the state macOS reports after."""
    value = _call("set_login_item", "unavailable", bool(enabled))
    return value if value in LOGIN_ITEM_STATES else "unavailable"


def open_login_items_settings() -> None:
    """Open System Settings at General → Login Items."""
    _call("open_login_items_settings", None)


def open_notification_settings() -> bool:
    """Open System Settings at Notifications, at RespectASO's own entry where
    macOS allows it. True when macOS opened it; False without the Mac app."""
    return _call("open_notification_settings", False) is True


# ---- the rules, pure -------------------------------------------------------


def permission_from(status: int) -> str:
    """The PERMISSIONS value for a UNAuthorizationStatus raw value."""
    if status == _UN_NOT_DETERMINED:
        return "not_determined"
    if status == _UN_DENIED:
        return "denied"
    if status in _UN_GRANTED:
        return "granted"
    return "unavailable"


def notification_settings_urls(bundle_id: str | None, macos_major: int) -> list[str]:
    """The addresses that open System Settings at Notifications, best first:
    the app's own entry (macOS 13 and later, by its bundle identifier), then
    the list of every app. Only these two shapes ever reach macOS."""
    urls = [NOTIFICATION_SETTINGS]
    plain = bool(bundle_id) and all(c.isascii() and (c.isalnum() or c in ".-") for c in bundle_id)
    if plain and macos_major >= MIN_APP_NOTIFICATION_SETTINGS_MACOS:
        urls.insert(0, APP_NOTIFICATION_SETTINGS.format(bundle_id))
    return urls


def in_applications_folder(bundle_path: str, home: Path | None = None) -> bool:
    """Whether the app runs from /Applications or ~/Applications (or a folder
    inside either): macOS should only open an app at login from a place it
    stays, never from a disk image, Downloads or a translocated copy."""
    folders = (Path("/Applications"), (home or Path.home()) / "Applications")
    return any(parent in folders for parent in Path(bundle_path).parents)


def login_item_state_from(*, bundled: bool, macos_major: int, bundle_path: str,
                          status: int | None) -> str:
    """The LOGIN_ITEM_STATES value for what the running app knows about itself."""
    if not bundled:
        return "unavailable"
    if macos_major < MIN_LOGIN_ITEM_MACOS:
        return "needs_newer_macos"
    if not in_applications_folder(bundle_path):
        return "not_in_applications"
    if status == _SM_ENABLED:
        return "enabled"
    if status == _SM_REQUIRES_APPROVAL:
        return "requires_approval"
    return "disabled"


def login_question_decision(state: str) -> str:
    """What the first launch does with the login question for a state.

    "ask": show it (and never again after an answer). "settled": RespectASO
    already opens at login, or waits for approval, so the question is marked
    answered without showing it. "not_yet": it cannot be answered from here
    (a copy outside Applications, an old macOS, a source run), so it waits
    for a launch where it can.
    """
    if state == "disabled":
        return "ask"
    if state in ("enabled", "requires_approval"):
        return "settled"
    return "not_yet"


# ---- the native toolbar and the menu bar ---------------------------------------
#
# In the Mac app the five sections, Activity, the Pro button, YouTube, Help and
# Settings live in a native macOS toolbar and the menu bar (owner, 2026-12-14);
# Settings are ordinary pages of the one window, with their own tab bar, opened
# from the toolbar's gear and the app menu (owner, 2026-12-18). Each page hands the Mac app what to show: chrome() builds it
# from the page's own context, static/js/native-chrome.js sends it, and
# desktop/mac_integration.py draws it. Without the native toolbar (Docker,
# a browser, a toolbar that failed to appear) the page keeps its web top bar.

SETTINGS_TITLE = "Settings"

SECTION_LABELS = (("apps", "Apps"), ("keywords", "Keywords"), ("discover", "Discover"),
                  ("store", "Store"), ("rivals", "Rivals"))


def has_native_chrome() -> bool:
    """True only when the Mac app's toolbar is on screen, so the page may
    leave out its own top bar: navigation is never lost."""
    return bool(_call("has_native_chrome", False))


def chrome(context) -> dict:
    """What the toolbar, the menu bar and the Dock show for this page, from the
    same context the web top bar is drawn from (aso.context_processors.nav,
    pro_button and whats_new)."""
    from django.urls import reverse

    get = context.get
    section = get("nav_section") or ""
    locks = get("section_locks") or {}
    links = get("links") or {}
    # Keywords, Store and Rivals reopen the page of theirs shown last (aso/sections.py).
    urls = {"apps": reverse("aso:apps"), "discover": get("discover_url") or "",
            **{key: reverse("aso:section", args=[key]) for key in ("keywords", "store", "rivals")}}
    dot = bool(get("show_whats_new_notice"))
    help_items = []
    if get("routine_url"):
        help_items.append({"label": "Your routine", "url": get("routine_url")})
    help_items += [
        {"label": "How the scores work", "url": reverse("aso:methodology")},
        {"label": "What's new", "url": reverse("aso:whats_new"), "dot": dot},
        {"label": "Install and update", "url": get("setup_guide_url") or ""},
        {},
        {"label": "Follow on X", "url": links.get("x", ""), "external": True},
        {"label": "Source code on GitHub", "url": links.get("github", ""), "external": True},
        {"label": "Contact us", "url": "mailto:" + links.get("contact", ""), "external": True},
        {},
        {"label": "Respectlytics: privacy-first app analytics", "url": links.get("respectlytics", ""),
         "external": True, "logo": "respectlytics-mark-32.png"},
    ]
    pro = get("pro_button")
    return {
        "section": section,
        "title": next((label for key, label in SECTION_LABELS if key == section), None)
        or (SETTINGS_TITLE if section == "settings" else "RespectASO"),
        "sections": [{"key": key, "label": label, "url": urls[key], "lock": locks.get(key, "")}
                     for key, label in SECTION_LABELS],
        "todo": int(get("todo_count") or 0),
        "pro": {"label": pro["label"], "url": pro["url"]} if pro else None,
        "respectlytics": {"label": "Respectlytics", "tip": "Respectlytics: privacy-first app analytics",
                          "url": links.get("respectlytics", "")},
        "youtube": {"label": "The Creator Behind", "tip": "Watch The Creator Behind on YouTube",
                    "url": links.get("youtube", "")},
        "help": help_items,
        "whats_new": dot,
        "settings": get("settings_url") or "",
    }
