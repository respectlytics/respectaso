"""What RespectASO writes about an error: the log file, the line an
unexpected error shows on screen, and the text its Copy details button puts
on the clipboard. Both editions use it (docs/development/ASC_CONNECT_ROBUSTNESS_PLAN.md,
Parts 4 and 5).

- ``redact`` takes out anything password-like: private key blocks, tokens
  (JWTs, licence keys, bearer tokens), AI provider keys, ``name=value`` pairs
  whose name says key, token, secret or password, email addresses, and any
  secret a provider registered (``register_secrets``: the Pro edition's saved
  AI keys).
- ``home_to_tilde`` writes the user's home folder as ``~``, only when the
  home folder is known for certain; otherwise the path stays as it is.
- ``RedactingFormatter`` applies both to every line the log file and the
  console get, tracebacks included.
- ``capture`` turns an exception into a one-line ``reference`` and a plain
  ``report`` built from a whitelist (versions, time, the request's path, the
  error's kind, message and frames), never from the log.

Nothing here logs, so the formatter can never call itself.
"""

from __future__ import annotations

import logging
import os
import platform
import re
import sys
import threading
import traceback
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

# --------------------------------------------------------------------- secrets

_REMOVED = "[removed]"
# Names whose value is a secret, in name=value, name: value and both JSON/Python quote styles.
_SECRET_NAMES = (r"(?:x-)?api[_-]?key|apikey|access[_-]?token|refresh[_-]?token|id[_-]?token|auth[_-]?token|"
                 r"client[_-]?secret|secret[_-]?key|secret|password|passwd|license[_-]?key|private[_-]?key")
_PATTERNS: tuple[tuple[re.Pattern, str], ...] = (
    # A private key block (an App Store Connect .p8, the Apple Ads key), even cut off.
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.DOTALL),
     "[private key removed]"),
    # The same key as base64, the way the connect form sends a dropped file, and its bare body.
    (re.compile(r"LS0tLS1CRUdJTi[A-Za-z0-9+/=]{20,}"), "[private key removed]"),
    (re.compile(r"\bMIG[A-Za-z0-9+/]AgEA[A-Za-z0-9+/=]{20,}"), "[private key removed]"),
    # JWTs: licence keys, Apple tokens, the Apple Ads client secret.
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]*"), "[token removed]"),
    (re.compile(r"(?i)\b(bearer)\s+(?=[A-Za-z0-9._~+/\-]*\d)[A-Za-z0-9._~+/\-]{16,}=*"), r"\1 [token removed]"),
    (re.compile(r"(?i)\b(authorization\s*[:=]\s*basic)\s+[A-Za-z0-9+/]{8,}=*"), r"\1 [token removed]"),
    # AI provider keys by their shape (saved keys are also removed by value, register_secrets).
    (re.compile(r"\bsk-(?:or-v1-|ant-[a-z0-9]+-|proj-)?(?=[A-Za-z0-9_\-]*\d)[A-Za-z0-9_\-]{16,}"), "[key removed]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"), "[key removed]"),
    (re.compile(r"\b(?:gsk|pk|rk)_[A-Za-z0-9_\-]{12,}"), "[key removed]"),
    (re.compile(r"\bxai-[A-Za-z0-9_\-]{12,}"), "[key removed]"),
    # name=value in a URL, a form or a message; a bare key= only as a URL parameter (?key=, &key=).
    # A bare "token" counts here and in quotes (a saved access token), not as "token: ..." in prose.
    (re.compile(r"(?i)\b(" + _SECRET_NAMES + r"|token)=([^\s&\"',;)\[]+)"), r"\1=" + _REMOVED),
    (re.compile(r"(?i)([?&]key)=([^\s&\"',;)\[]+)"), r"\1=" + _REMOVED),
    # "name": "value" and 'name': 'value' (JSON, a Python dict), and name: value (a header).
    (re.compile(r"(?i)(([\"'])(?:" + _SECRET_NAMES + r"|token)\2\s*:\s*)([\"'])(?:(?!\3).)*\3"),
     r"\1\3" + _REMOVED + r"\3"),
    (re.compile(r"(?i)(?<![\w\"'])((?:" + _SECRET_NAMES + r"):[^\S\n]*)(?![\"'\[])[^\s,;]+"), r"\1" + _REMOVED),
    # Email addresses (a licence's owner).
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b"), "[email removed]"),
)

_providers: list[Callable[[], Iterable[str]]] = []


def register_secrets(provider: Callable[[], Iterable[str]]) -> None:
    """Add a function that returns secrets to take out wherever they are,
    whatever their shape (the Pro edition registers its saved AI keys). It
    is called for every line, so it must be fast, and it must never log."""
    if provider not in _providers:
        _providers.append(provider)


def _registered() -> list[str]:
    found: list[str] = []
    for provider in _providers:
        try:
            found.extend(s for s in provider() if isinstance(s, str) and len(s) >= 8)
        except Exception:  # noqa: BLE001, S112 (a provider that fails must never stop a log line, nor log)
            continue
    return found


def redact(text, extra: Iterable[str] = ()) -> str:
    """``text`` without anything password-like. ``extra`` are more secrets
    to take out, such as a key typed in Settings and not saved yet."""
    if not text:
        return ""
    out = str(text)
    for secret in sorted({s for s in [*extra, *_registered()] if isinstance(s, str) and len(s) >= 8},
                         key=len, reverse=True):
        out = out.replace(secret, "[key removed]")
    for pattern, replacement in _PATTERNS:
        out = pattern.sub(replacement, out)
    return out


# ----------------------------------------------------------------- home folder

def home_folder() -> str | None:
    """The user's home folder, only when it is certain: the password
    database and $HOME agree, and it is an absolute path below the root
    with at least two parts (``/Users/name``). None otherwise."""
    try:
        import pwd

        from_database = pwd.getpwuid(os.getuid()).pw_dir
    except Exception:  # noqa: BLE001 (no password database entry: the path stays as it is)
        return None
    from_env = os.environ.get("HOME", "")
    if not from_database or not from_env:
        return None
    home = os.path.normpath(from_database)
    if home != os.path.normpath(from_env) or not os.path.isabs(home):
        return None
    if len([part for part in home.split("/") if part]) < 2:
        return None
    return home


def home_to_tilde(text: str) -> str:
    """``text`` with the home folder written as ``~`` where a path starts
    with it; any other path, and everything when the home folder is not
    certain, stays as it is."""
    if not text:
        return text or ""
    home = home_folder()
    if not home:
        return text
    # Not inside a longer path (/Volumes/Backup/Users/name), and only where the home folder ends.
    return re.sub(r"(?<![\w./~-])" + re.escape(home) + r"(?=[/\s'\"),:;\]>]|$)", "~", text)


def clean(text) -> str:
    """What the log file and a copied report may hold."""
    return home_to_tilde(redact(text))


_guard = threading.local()


class RedactingFormatter(logging.Formatter):
    """The usual formatter, then ``clean`` over the whole line, traceback
    included. A line that cannot be checked is written as its time, level
    and logger with a note, never as it is."""

    def format(self, record: logging.LogRecord) -> str:
        if getattr(_guard, "busy", False):
            return f"{self.formatTime(record, self.datefmt)} {record.levelname} {record.name}: [line left out]"
        _guard.busy = True
        try:
            return clean(super().format(record))
        except Exception:  # noqa: BLE001 (logging must never fail; an unchecked line is left out)
            return (f"{self.formatTime(record, self.datefmt)} {record.levelname} {record.name}: "
                    "[this line could not be checked for secrets and was left out]")
        finally:
            _guard.busy = False


# ---------------------------------------------------------------- the report

# RespectASO's own code, as a frame's file starts once made relative.
OWN_CODE = ("aso_pro/", "aso/", "llm_providers/", "licensing/", "core/", "desktop/")
MESSAGE_LIMIT = 160
REPORT_MESSAGE_LIMIT = 600


def _relative(filename: str) -> str:
    """A frame's file without the folders above the app or the package:
    ``aso_pro/asc/roles.py``, ``django/core/handlers/base.py``."""
    name = (filename or "").replace("\\", "/")
    for marker in ("/site-packages/", "/dist-packages/"):
        if marker in name:
            return name.split(marker, 1)[1]
    try:
        from django.conf import settings

        base = str(settings.BASE_DIR).replace("\\", "/").rstrip("/") + "/"
        if name.startswith(base):
            return name[len(base):]
    except Exception:  # noqa: BLE001, S110 (no settings: fall back to the name alone)
        pass
    if name.startswith("/"):
        for own in OWN_CODE:
            if "/" + own in name:
                return own + name.split("/" + own, 1)[1]
        return name.rsplit("/", 1)[-1]
    return name


def _frames(exc: BaseException) -> list[tuple[str, int, str]]:
    tb = exc.__traceback__
    return [(_relative(f.filename), f.lineno or 0, f.name) for f in traceback.extract_tb(tb)] if tb else []


def _place(exc: BaseException) -> str:
    """The deepest frame in RespectASO's own code, as ``file:line``."""
    frames = _frames(exc)
    for name, line, _function in reversed(frames):
        if name.startswith(OWN_CODE):
            return f"{name}:{line}"
    return f"{frames[-1][0]}:{frames[-1][1]}" if frames else ""


def _message(exc: BaseException, limit: int) -> str:
    text = getattr(exc, "message", None) or str(exc) or ""
    text = " ".join(clean(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _chain(exc: BaseException) -> list[BaseException]:
    seen, out = set(), []
    while exc is not None and id(exc) not in seen and len(out) < 5:
        seen.add(id(exc))
        out.append(exc)
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    return out


def _version() -> str:
    try:
        from django.conf import settings

        return str(settings.VERSION)
    except Exception:  # noqa: BLE001 (a report without the version still helps)
        return ""


def _edition() -> str:
    try:
        from django.conf import settings

        pro = "aso_pro" in settings.INSTALLED_APPS
        where = "Mac app" if getattr(settings, "IS_NATIVE_APP", False) else "Docker or server"
        return f"{'Pro' if pro else 'Free'}, {where}"
    except Exception:  # noqa: BLE001 (a report without the edition still helps)
        return ""


def _system() -> str:
    try:
        mac = platform.mac_ver()[0]
        return f"macOS {mac}" if mac else f"{platform.system()} {platform.release()}".strip()
    except Exception:  # noqa: BLE001 (a report without the system still helps)
        return ""


def reference(exc: BaseException) -> str:
    """One line that says what failed and where: ``ASCError: Invalid vendor
    number specified. (aso_pro/asc/roles.py:136, RespectASO 3.4.2)``."""
    try:
        where = ", ".join(part for part in (_place(exc), f"RespectASO {_version()}".strip()) if part)
        message = _message(exc, MESSAGE_LIMIT)
        head = type(exc).__name__ + (f": {message}" if message else "")
        return f"{head} ({where})" if where else head
    except Exception:  # noqa: BLE001 (the reference must never fail the error page)
        return type(exc).__name__


def report(exc: BaseException, request=None) -> str:
    """The text Copy details puts on the clipboard: what is needed to
    understand the failure, built from a whitelist, nothing secret."""
    lines = ["RespectASO error report"]
    try:
        for label, value in (("Version", _version()), ("Edition", _edition()), ("System", _system()),
                             ("Python", platform.python_version()),
                             ("Time (UTC)", datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"))):
            if value:
                lines.append(f"{label}: {value}")
        if request is not None:
            path = clean(getattr(request, "path", "") or "")
            lines.append(f"Request: {getattr(request, 'method', '')} {path}".rstrip())
        for index, item in enumerate(_chain(exc)):
            lines.append("")
            lines.append(("Error: " if index == 0 else "Caused by: ") + type(item).__name__)
            status = getattr(item, "status", None)
            if status:
                lines.append(f"Status: {status}")
            message = _message(item, REPORT_MESSAGE_LIMIT)
            if message:
                lines.append(f"Message: {message}")
            # What another system answered in its own words (a store's error code and detail),
            # read through the same redaction as the message.
            for label, name in (("Answer code", "apple_code"), ("Answer", "detail"), ("Reasons", "reasons")):
                value = getattr(item, name, None)
                if isinstance(value, (tuple, list)):
                    value = ", ".join(str(v) for v in value)
                if value:
                    lines.append(f"{label}: {clean(str(value))[:REPORT_MESSAGE_LIMIT]}")
            for name, line, function in _frames(item)[-25:]:
                lines.append(f"  {name}:{line} in {function}")
    except Exception as failure:  # noqa: BLE001 (a partial report is better than none)
        lines.append(f"(the rest of the report could not be built: {type(failure).__name__})")
    return "\n".join(lines)


def on_screen(exc: BaseException) -> str:
    """The reference as a screen shows it: no long dash from an error's own
    text (aso.copy_rules)."""
    try:
        from aso.copy_rules import no_long_dash

        return no_long_dash(reference(exc))
    except Exception:  # noqa: BLE001 (the plain reference is still better than none)
        return reference(exc)


def capture(exc: BaseException | None = None, request=None) -> dict:
    """{"reference", "report"} for ``exc``, or for the exception being
    handled now. Never raises; empty strings when there is no exception."""
    if exc is None:
        exc = sys.exc_info()[1]
    if exc is None:
        return {"reference": "", "report": ""}
    return {"reference": on_screen(exc), "report": report(exc, request)}
