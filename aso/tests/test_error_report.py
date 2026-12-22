"""What an unexpected error shows and what the log file keeps (aso/error_report.py,
docs/development/ASC_CONNECT_ROBUSTNESS_PLAN.md, parts 4 and 5).

Nothing password-like reaches the log or a copied report; the home folder is
written as "~" only when it is certainly this user's; a script's 500 carries
one line that names what failed and the details to copy; the panel that shows
them (static/js/error-details.js) never disturbs the page."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.template import Context, Template
from django.test import SimpleTestCase

from aso import error_report
from aso.error_report import RedactingFormatter, home_to_tilde, redact

PEM = ("-----BEGIN PRIVATE KEY-----\nMIGTAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBHkwdwIBAQQg\n"
       "aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789abcdefgh\n-----END PRIVATE KEY-----")
JWT = ("eyJhbGciOiJFUzI1NiIsImtpZCI6IjVVUVRQRlE1R1giLCJ0eXAiOiJKV1QifQ."
       "eyJpc3MiOiJhNjVjNWRiYS0xMzE4LTQ4ODAiLCJleHAiOjE3NjU1MDAwMDB9."
       "c2lnbmF0dXJlLWJ5dGVzLWhlcmUtMTIzNDU2Nzg5MA")
SECRETS = {
    "pem": PEM,
    "jwt": JWT,
    "bearer": "Authorization: Bearer abcDEF1234567890ghijKLMN",
    "anthropic": "sk-ant-api03-AbCdEf1234567890GhIjKlMnOpQr",
    "openai": "sk-proj-Zx9Yw8Vu7Ts6Rq5Po4Nm3Lk2",
    # Made-up values, joined from pieces so the source holds no secret-shaped literal (gitleaks).
    "google": "AI" + "zaSyD-1234567890abcdefghijklmnopqrstu",
    "groq": "gsk_abc123def456ghi789jkl012mno345",
    "api_key": "api_" + "key=" + "hunter2hunter2",
    "password": "pass" + "word=" + "correct-horse-battery",
    "query": "https://example.com/v1/x?" + "key=" + "AI" + "zaSyQ0987654321zyxwvutsrqponmlkji",
    "json": '{"tok' + 'en": "tok_9f8e7d6c5b4a3210"}',
    "dict": "{'api_" + "key': '" + "dict9f8e7d6c5b4a3210'}",
    "email": "someone.private@example.org",
}
SAFE = ["Basic settings saved", "Bearer capacity is low", "sort key=popularity", "cache_key=us:fitness",
        "keyword sk-fitness-tracker-app", "token: refreshed", "Settings, App Store Connect"]


def _secret_parts(text: str) -> list[str]:
    """The parts of ``text`` that must never survive: the value after a name."""
    for sep in ("=", ": ", ":"):
        if sep in text and not text.startswith(("http", "{", "Authorization")):
            return [text.split(sep, 1)[1]]
    if text.startswith("Authorization"):
        return [text.rsplit(" ", 1)[1]]
    if text.startswith("http"):
        return [text.split("key=", 1)[1]]
    if text.startswith("{"):
        return ["9f8e7d6c5b4a3210"]
    if text.startswith("-----"):
        return ["MIGTAgEAMBMGByqGSM49", "aBcDeFgHiJkLmNoPqRsTuVwXyZ"]
    return [text]


class RedactTest(SimpleTestCase):
    def test_every_secret_shape_is_taken_out(self):
        for name, secret in SECRETS.items():
            with self.subTest(name=name):
                out = redact(f"failed with {secret} today")
                for part in _secret_parts(secret):
                    self.assertNotIn(part, out)
                self.assertIn("failed with", out)
                self.assertIn("today", out)

    def test_ordinary_words_stay(self):
        for text in SAFE:
            with self.subTest(text=text):
                self.assertEqual(redact(text), text)

    def test_a_registered_secret_of_any_shape_goes(self):
        # Put back what was registered (the Pro edition's saved keys), never clear it.
        self.addCleanup(error_report._providers.__setitem__, slice(None), list(error_report._providers))
        error_report.register_secrets(lambda: ["my-own-key-42"])
        self.assertNotIn("my-own-key-42", redact("the server said my-own-key-42 is wrong"))

    def test_a_provider_that_fails_never_stops_the_line(self):
        def broken():
            raise OSError("disk")

        self.addCleanup(error_report._providers.__setitem__, slice(None), list(error_report._providers))
        error_report.register_secrets(broken)
        self.assertEqual(redact("plain line"), "plain line")


class HomeFolderTest(SimpleTestCase):
    def home(self, database, env):
        entry = mock.Mock(pw_dir=database)
        return mock.patch("pwd.getpwuid", return_value=entry), mock.patch.dict(os.environ, {"HOME": env})

    def tilde(self, text, database="/Users/ann smith", env="/Users/ann smith"):
        first, second = self.home(database, env)
        with first, second:
            return home_to_tilde(text)

    def test_the_home_folder_becomes_tilde(self):
        self.assertEqual(self.tilde("open /Users/ann smith/Library/x.log now"), "open ~/Library/x.log now")
        self.assertEqual(self.tilde("'/Users/ann smith'"), "'~'")

    def test_other_paths_stay(self):
        for text in ("/Users/ann smithers/x", "/Volumes/Backup/Users/ann smith/x", "/Users", "/Users/bob/x"):
            with self.subTest(text=text):
                self.assertEqual(self.tilde(text), text)

    def test_nothing_changes_when_the_home_folder_is_not_certain(self):
        text = "open /Users/ann smith/x"
        self.assertEqual(self.tilde(text, env="/private/var/root"), text)    # $HOME disagrees
        self.assertEqual(self.tilde(text, env=""), text)
        self.assertEqual(self.tilde("/x/y", database="/", env="/"), "/x/y")   # the root is never a home
        self.assertEqual(self.tilde("/srv/y", database="/srv", env="/srv"), "/srv/y")   # one part only
        with mock.patch("pwd.getpwuid", side_effect=KeyError("no entry")):
            self.assertEqual(home_to_tilde(text), text)


class LogFileTest(SimpleTestCase):
    """Through a real file handler with the formatter the settings name."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.path = Path(folder) / "respectaso.log"
        handler = logging.FileHandler(self.path, encoding="utf-8")
        handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        self.logger = logging.getLogger("aso.tests.redacting")
        self.logger.propagate = False
        self.logger.addHandler(handler)
        self.addCleanup(self.logger.removeHandler, handler)
        self.addCleanup(handler.close)

    def read(self):
        for handler in self.logger.handlers:
            handler.flush()
        return self.path.read_text(encoding="utf-8")

    def test_no_secret_reaches_the_file(self):
        home = error_report.home_folder()
        for name, secret in SECRETS.items():
            self.logger.warning("message %s", secret)
            self.logger.warning(f"inline {secret}")
            try:
                raise ValueError(f"raised with {secret}")
            except ValueError:
                self.logger.exception("in a traceback %s", name)
        if home:
            self.logger.warning("a key at %s/Library/x.p8", home)
        text = self.read()
        for secret in SECRETS.values():
            for part in _secret_parts(secret):
                self.assertNotIn(part, text)
        self.assertIn("Traceback (most recent call last)", text)
        self.assertIn("ValueError: raised with", text)
        if home:
            self.assertNotIn(home + "/", text)
            self.assertIn("a key at ~/Library/x.p8", text)

    def test_a_line_that_cannot_be_checked_is_left_out(self):
        with mock.patch("aso.error_report.clean", side_effect=RuntimeError("bad")):
            self.logger.warning("secret %s", JWT)
        text = self.read()
        self.assertNotIn(JWT, text)
        self.assertIn("[this line could not be checked for secrets and was left out]", text)

    def test_every_log_handler_of_both_editions_redacts(self):
        for path in ("core/settings.py", "_public_overrides/core/settings.py"):
            file = Path(settings.BASE_DIR) / path
            if not file.exists():
                continue
            text = file.read_text()
            with self.subTest(path=path):
                self.assertEqual(text.count('"class": "aso.error_report.RedactingFormatter"'), 2)
                self.assertIn('"formatter": "redacting"', text)
                self.assertIn('"root": {"handlers": ["console"]', text)
        for handler in logging.getLogger("django.request").handlers + logging.getLogger().handlers:
            if handler.formatter is not None and isinstance(handler, logging.StreamHandler):
                with self.subTest(handler=handler):
                    self.assertIsInstance(handler.formatter, RedactingFormatter)


class ReferenceTest(SimpleTestCase):
    def raised(self, exc):
        try:
            raise exc
        except type(exc) as caught:
            return caught

    def test_the_line_names_class_message_place_and_version(self):
        exc = self.raised(ValueError("Invalid vendor number specified. Try again."))
        line = error_report.reference(exc)
        self.assertRegex(line, r"^ValueError: Invalid vendor number specified\. Try again\. "
                               r"\(aso/tests/test_error_report\.py:\d+, RespectASO \S+\)$")

    def test_the_report_holds_the_chain_and_no_source(self):
        try:
            try:
                raise KeyError("inner")
            except KeyError as inner:
                raise RuntimeError(f"outer with {JWT}") from inner
        except RuntimeError as exc:
            text = error_report.report(exc)
        self.assertIn("Error: RuntimeError", text)
        self.assertIn("KeyError", text)
        self.assertIn("aso/tests/test_error_report.py", text)
        self.assertNotIn(JWT, text)
        self.assertNotIn("raise RuntimeError", text)       # no source lines
        self.assertNotIn(str(settings.BASE_DIR), text)      # paths of our code are relative

    def test_the_line_on_screen_holds_no_secret(self):
        # A screenshot is the channel: the reference and the script's JSON pass the same filter.
        for name, secret in SECRETS.items():
            with self.subTest(name=name):
                exc = self.raised(ValueError(f"Apple refused {secret}"))
                line = error_report.on_screen(exc)
                captured = error_report.capture(exc)
                for part in _secret_parts(secret):
                    self.assertNotIn(part, line)
                    self.assertNotIn(part, captured["reference"])
                    self.assertNotIn(part, captured["report"])

    def test_another_systems_own_answer_is_in_the_report_without_secrets(self):
        # A store's error carries its own code and detail (aso_pro ASCError, PlayError): both are in
        # the report, through the same filter.
        for name, secret in SECRETS.items():
            with self.subTest(name=name):
                exc = self.raised(ValueError("refused"))
                exc.apple_code, exc.detail, exc.reasons = "NOT_AUTHORIZED", f"Key {secret} expired.", ("one", "two")
                text = error_report.report(exc)
                self.assertIn("Answer code: NOT_AUTHORIZED", text)
                self.assertIn("Answer: Key ", text)
                self.assertIn("Reasons: one, two", text)
                for part in _secret_parts(secret):
                    self.assertNotIn(part, text)

    def test_on_screen_has_no_long_dash(self):
        exc = self.raised(ValueError("a — b – c"))
        self.assertNotRegex(error_report.on_screen(exc), "[–—]")


class ServerErrorPageTest(SimpleTestCase):
    def test_the_page_renders_with_no_request(self):
        from django.template import loader

        html = loader.get_template("500.html").render({})
        self.assertIn("Something went wrong", html)
        self.assertNotIn("Copy details", html)
        html = loader.get_template("500.html").render({"reference": "ValueError: x (aso/a.py:1, RespectASO 3)",
                                                       "report": "Error: ValueError"})
        self.assertIn("ValueError: x (aso/a.py:1, RespectASO 3)", html)
        self.assertIn('id="copy-details"', html)
        self.assertIn("Error: ValueError", html)

    def test_it_uses_variables_only(self):
        # No tag that needs a request, a URL or a translation: the handler renders it with none.
        allowed = {"extends", "block", "endblock", "if", "else", "endif", "comment", "endcomment"}
        for name in ("500.html", "error_standalone.html"):
            source = (Path(settings.BASE_DIR) / "aso/templates" / name).read_text()
            tags = {t for t in re.findall(r"{%\s*(\w+)", source)}
            with self.subTest(name=name):
                self.assertLessEqual(tags, allowed)
        Template((Path(settings.BASE_DIR) / "aso/templates/error_standalone.html").read_text()).render(Context({}))


NODE_HARNESS = r"""
const fs = require('fs');
const shown = [];
function El(attrs) { this.attrs = attrs || {}; this.textContent = ''; this.value = '';
  const set = new Set((this.attrs['class'] || '').split(' ').filter(Boolean));
  this.classList = { add: c => set.add(c), remove: c => set.delete(c), contains: c => set.has(c),
                     toggle: (c, on) => { if (on === undefined ? !set.has(c) : on) set.add(c); else set.delete(c); } };
  this.focus = () => {}; this.select = () => {}; }
const parts = { '[data-error-reference]': new El(), '[data-error-copy]': new El(),
                '[data-error-log]': new El({'class': 'hidden'}), '[data-error-text]': new El({'class': 'hidden'}) };
const box = new El({'class': 'hidden'});
box.querySelector = s => parts[s];
box.contains = () => true;
const listeners = {};
global.window = global;
let modal = null;
const body = { appendChild: el => { el.parentNode = body; } };
global.document = { getElementById: id => id === 'error-details' ? box : null, body,
                    querySelector: s => (s === 'dialog:modal' ? modal : null),
                    addEventListener: (type, fn) => { listeners[type] = fn; } };
function answer(status, type, body) {
  return { status, headers: { get: () => type },
           clone() { return { json: () => body === null ? Promise.reject(new Error('x')) : Promise.resolve(body) }; } };
}
let next = null;
window.fetch = () => Promise.resolve(next);
eval(fs.readFileSync(ENGINE_PATH, 'utf8'));
const out = {};
const tick = () => new Promise(r => setTimeout(r, 5));
(async () => {
  next = answer(200, 'application/json', {reference: 'r', report: 'x'});
  const same = await window.fetch('/a');
  out.samePromiseAnswer = same === next;
  await tick(); out.after200 = box.classList.contains('hidden');
  next = answer(500, 'application/json', {error: 'plain'});
  await window.fetch('/a'); await tick(); out.after500plain = box.classList.contains('hidden');
  next = answer(500, 'text/html', null);
  await window.fetch('/a'); await tick(); out.afterHtml = box.classList.contains('hidden');
  next = answer(500, 'application/json', {reference: 'ValueError: v (a.py:1, RespectASO 3)', report: 'Error: ValueError'});
  await window.fetch('/a'); await tick();
  out.shown = !box.classList.contains('hidden');
  out.onBody = box.parentNode === body;
  out.reference = parts['[data-error-reference]'].textContent;
  window.copyTextToClipboard = () => Promise.reject(new Error('no clipboard'));
  listeners.click({ target: { closest: s => s === '[data-error-copy]' ? parts[s] : null } });
  await tick();
  out.fallbackShown = !parts['[data-error-text]'].classList.contains('hidden');
  out.fallbackText = parts['[data-error-text]'].value;
  out.copyLabel = parts['[data-error-copy]'].textContent;
  listeners.click({ target: { closest: s => s === '[data-notice-close]' ? {} : null } });
  box.classList.add('hidden');
  await window.fetch('/a'); await tick();
  out.closedStaysClosed = box.classList.contains('hidden');
  window.fetch = window.fetch;  // a page that loads the script twice wraps once
  eval(fs.readFileSync(ENGINE_PATH, 'utf8'));
  modal = { appendChild: el => { el.parentNode = modal; } };
  next = answer(503, 'application/json', {reference: 'other', report: 'r'});
  await window.fetch('/b'); await tick();
  out.otherShown = !box.classList.contains('hidden');
  out.inModal = box.parentNode === modal;
  console.log(JSON.stringify(out));
})();
"""


class ErrorPanelScriptTest(SimpleTestCase):
    def test_the_panel_under_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        engine = Path(settings.BASE_DIR) / "static/js/error-details.js"
        script = NODE_HARNESS.replace("ENGINE_PATH", json.dumps(str(engine)))
        done = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertTrue(out["samePromiseAnswer"], "The page gets Apple's own response object.")
        self.assertTrue(out["after200"])
        self.assertTrue(out["after500plain"], "A 500 without the details is the page's own message only.")
        self.assertTrue(out["afterHtml"])
        self.assertTrue(out["shown"])
        self.assertEqual(out["reference"], "ValueError: v (a.py:1, RespectASO 3)")
        self.assertTrue(out["fallbackShown"])
        self.assertEqual(out["fallbackText"], "Error: ValueError")
        self.assertEqual(out["copyLabel"], "Press Command-C to copy")
        self.assertTrue(out["closedStaysClosed"])
        self.assertTrue(out["otherShown"])
        self.assertTrue(out["onBody"])
        self.assertTrue(out["inModal"], "Above an open dialog, the panel lives inside it.")

    def test_both_base_templates_load_it_before_page_scripts(self):
        for path in ("aso/templates/aso/base.html", "_public_overrides/aso/templates/aso/base.html"):
            file = Path(settings.BASE_DIR) / path
            if not file.exists():
                continue
            text = file.read_text()
            with self.subTest(path=path):
                head = text[:text.index("</head>")]
                self.assertIn("js/error-details.js", head)
                self.assertIn("js/clipboard.js", head)
                self.assertIn('{% include "aso/partials/error_details.html" %}', text)
