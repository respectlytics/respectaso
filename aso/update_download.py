"""Download Update in the Mac app: RespectASO fetches the new .dmg itself (owner, 2026-12-22).

The update bar used to link to the .dmg on GitHub, and the Mac app hands every outside link to
the browser, so a click opened a browser tab. pywebview's own download setting was looked at
first (ALLOW_DOWNLOADS, pywebview 6.2.1): it asks where to save with a Save panel, shows no
progress and only logs a failure, so a 280 MB download could fail without the person ever
hearing of it. This module is the download instead:

- Only the .dmg the stored update answer names is fetched (aso/update_check.py, the same host
  allowlist), never a URL from the page.
- It goes to ~/Downloads as ``RespectASO-<version>-macOS.dmg``, written to a hidden ``.part`` file
  first and renamed when whole, so a half file never looks finished. A copy already there that
  passes the check below is used instead; one that does not is never replaced, the new file
  takes the next free name (``(2)``) as a browser would.
- A dropped connection is waited out and the download carries on where it stopped (an HTTP
  range request); it gives up after NETWORK_PATIENCE_SECONDS without a single byte. A refusal
  (a 4xx) stops at once; a server error is tried a few times. A full disk stops with what to do.
- The Mac stays awake while it runs (caffeinate, for this process only).
- Before it is offered, the file is checked: its size, then the app inside must be notarized
  and signed by Loheden AI Solutions AB and carry the version that was offered. A file that
  fails is deleted. It is marked as downloaded from the internet, as a browser would, so macOS
  checks the app again when it is first opened.
- Then the disk image opens in Finder, where the person drags RespectASO into Applications;
  the bar's Restart (aso/desktop_bridge.py newer_installed) takes it from there.
"""

import errno
import logging
import os
import plistlib
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import update_check
from .user_agent import user_agent

logger = logging.getLogger(__name__)

TEAM = "Developer ID Application: Loheden AI Solutions AB (H36N96V763)"
CHUNK = 1024 * 1024
READ_TIMEOUT_SECONDS = 30
NETWORK_PATIENCE_SECONDS = 30 * 60
SERVER_ERROR_TRIES = 5
SPARE_BYTES = 100 * 1024 * 1024
TOOL_TIMEOUT_SECONDS = 180

_lock = threading.Lock()
_state = {"phase": "idle"}


def downloads_dir() -> Path:
    return Path.home() / "Downloads"


def status() -> dict:
    """What the bar shows: phase (idle, downloading, checking, ready, failed), version, percent,
    waiting (the network is gone and being waited out) and error (one line for the person)."""
    with _lock:
        return status_unlocked()


def start() -> dict:
    """Start downloading the offered update, unless it is already on its way or here."""
    offer = update_check.check_for_update()
    url, version = offer.get("download_url") or "", offer.get("latest") or ""
    if not (offer.get("update_available") and url and version):
        return {"phase": "failed", "error": "There is no update to download right now."}
    with _lock:
        if _state.get("version") == version and _state.get("phase") in ("downloading", "checking"):
            return status_unlocked()
        if _state.get("version") == version and _state.get("phase") == "ready" and Path(_state["path"]).exists():
            _open(Path(_state["path"]))
            return status_unlocked()
        _state.clear()
        _state.update({"phase": "downloading", "version": version, "received": 0, "total": 0, "waiting": False})
    threading.Thread(target=_guarded, args=(url, version), daemon=True, name="update-download").start()
    return status()


def status_unlocked() -> dict:
    """status() for a caller that already holds the lock."""
    state = dict(_state)
    total, received = state.pop("total", 0), state.pop("received", 0)
    state.pop("path", None)
    if state.get("phase") == "downloading":
        state["percent"] = int(received * 100 / total) if total else 0
    return state


def open_installer() -> bool:
    """The bar's Open installer: show the downloaded disk image in Finder again."""
    with _lock:
        path = Path(_state.get("path") or "")
        ready = _state.get("phase") == "ready"
    return ready and path.is_file() and _open(path)


def _set(**values) -> None:
    with _lock:
        _state.update(values)


def _fail(message: str) -> None:
    _set(phase="failed", error=message, waiting=False)


def _guarded(url: str, version: str) -> None:
    awake = _keep_awake()
    try:
        _run(url, version)
    except Exception:
        logger.exception("Update download failed")
        _fail("The download stopped. Try again.")
    finally:
        if awake is not None:
            awake.terminate()


def _keep_awake():
    try:
        return subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
    except OSError:
        return None


def _run(url: str, version: str) -> None:
    folder = downloads_dir()
    name = f"RespectASO-{version}-macOS.dmg"
    already = folder / name
    if already.is_file():
        # Downloaded before, by the bar or a browser: used as it is when it passes the check.
        _set(phase="checking", waiting=False)
        if verify(already, version):
            _set(phase="ready", path=str(already))
            _open(already)
            return
        _set(phase="downloading", received=0, total=0)
    part = folder / f".{name}.part"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        part.unlink(missing_ok=True)
    except OSError:
        _fail("RespectASO cannot write to your Downloads folder.")
        return
    if not _fetch(url, part):
        part.unlink(missing_ok=True)
        return
    _set(phase="checking", waiting=False)
    final = _free_name(folder, name)
    try:
        os.rename(part, final)
    except OSError:
        part.unlink(missing_ok=True)
        _fail("RespectASO cannot write to your Downloads folder.")
        return
    if not verify(final, version):
        final.unlink(missing_ok=True)
        _fail("The download could not be checked, so it was deleted. Try again.")
        return
    _mark_downloaded(final)
    _set(phase="ready", path=str(final))
    _open(final)


def _free_name(folder: Path, name: str) -> Path:
    """``name`` in ``folder``, or ``name (2)`` and on as a browser does, so no file is replaced."""
    path = folder / name
    stem, suffix = path.stem, path.suffix
    number = 2
    while path.exists():
        path = folder / f"{stem} ({number}){suffix}"
        number += 1
    return path


def _fetch(url: str, part: Path) -> bool:
    """Write the file at ``url`` to ``part``, carrying on after a dropped connection."""
    server_errors = 0
    last_progress = time.monotonic()
    pause = 5
    while True:
        received = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": user_agent()}
        if received:
            headers["Range"] = f"bytes={received}-"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                        timeout=READ_TIMEOUT_SECONDS) as response:
                if received and response.status != 206:
                    received = 0  # the server sent the whole file again
                length = int(response.headers.get("Content-Length") or 0)
                total = received + length if length else 0
                _set(total=total, received=received, waiting=False)
                if total and shutil.disk_usage(part.parent).free < total - received + SPARE_BYTES:
                    _fail(f"Your Mac needs {_gigabytes(total)} free in Downloads for the update.")
                    return False
                with open(part, "ab" if received else "wb") as out:
                    while chunk := response.read(CHUNK):
                        out.write(chunk)
                        received += len(chunk)
                        last_progress = time.monotonic()
                        pause = 5
                        _set(received=received)
            if total and received < total:
                raise ConnectionError("the connection ended early")
            if not received:
                _fail("The update could not be downloaded. Try again later.")
                return False
            return True
        except urllib.error.HTTPError as e:
            if e.code == 416 and received:
                part.unlink(missing_ok=True)  # what was kept no longer fits: start over
                continue
            if e.code >= 500 and server_errors < SERVER_ERROR_TRIES:
                server_errors += 1
                time.sleep(pause)
                pause = min(pause * 2, 60)
                continue
            logger.info("Update download: the server answered %s", e.code)
            _fail("The update could not be downloaded right now. Try again later.")
            return False
        except OSError as e:
            if isinstance(e, ssl.SSLCertVerificationError) or isinstance(getattr(e, "reason", None),
                                                                        ssl.SSLCertVerificationError):
                _fail("A network filter on this Mac blocked the download. Try another network.")
                return False
            if e.errno == errno.ENOSPC:
                _fail("Your Mac ran out of space while downloading. Free some space and try again.")
                return False
            if time.monotonic() - last_progress > NETWORK_PATIENCE_SECONDS:
                _fail("The download got no answer for a long time. Check your connection and try again.")
                return False
            logger.info("Update download: waiting for the network: %s", type(e).__name__)
            _set(waiting=True)
            time.sleep(pause)
            pause = min(pause * 2, 60)


def _gigabytes(size: int) -> str:
    return f"{size / 1_000_000_000:.1f} GB"


def verify(dmg: Path, version: str) -> bool:
    """True when the disk image holds RespectASO ``version``, notarized and signed by us."""
    mount = Path(tempfile.mkdtemp(prefix="respectaso-update-"))
    try:
        attached = subprocess.run(
            ["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mount), str(dmg)],
            capture_output=True, check=False, timeout=TOOL_TIMEOUT_SECONDS,
        )
        if attached.returncode != 0:
            return False
        try:
            app = mount / "RespectASO.app"
            with open(app / "Contents" / "Info.plist", "rb") as f:
                if str(plistlib.load(f).get("CFBundleShortVersionString")) != version:
                    return False
            assessed = subprocess.run(["/usr/sbin/spctl", "-a", "-t", "exec", "-vv", str(app)],
                                      capture_output=True, text=True, check=False, timeout=TOOL_TIMEOUT_SECONDS)
            said = assessed.stdout + assessed.stderr
            return (assessed.returncode == 0 and "source=Notarized Developer ID" in said
                    and f"origin={TEAM}" in said)
        finally:
            subprocess.run(["/usr/bin/hdiutil", "detach", "-force", str(mount)],
                           capture_output=True, check=False, timeout=TOOL_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired, ValueError, plistlib.InvalidFileException):
        logger.exception("Could not check the downloaded update")
        return False
    finally:
        try:
            mount.rmdir()
        except OSError:
            pass


def _mark_downloaded(path: Path) -> None:
    """Mark the file as a browser marks a download, so macOS checks the app when it opens."""
    value = f"0083;{int(time.time()):x};RespectASO;"
    subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine", value, str(path)],
                   capture_output=True, check=False, timeout=TOOL_TIMEOUT_SECONDS)


def _open(path: Path) -> bool:
    try:
        subprocess.Popen(["/usr/bin/open", str(path)])
    except OSError:
        logger.exception("Could not open the downloaded update")
        return False
    return True
