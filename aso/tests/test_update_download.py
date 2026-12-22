"""Download Update in the Mac app (aso/update_download.py): the .dmg is fetched by RespectASO
itself into Downloads, checked, and opened, so no browser tab opens (owner, 2026-12-22).

Each fault is made to happen: a dropped connection carries on where it stopped, a refusal
stops, a full disk is said, a file that fails the check is deleted, and only the .dmg the
stored update answer names is ever fetched.
"""

import errno
import io
import tempfile
import urllib.error
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse

from aso import desktop_bridge, update_download
from aso.tests.test_desktop_bridge import FakeBackend

DMG = "https://github.com/respectlytics/respectaso/releases/download/v9.9.0/RespectASO-9.9.0-macOS.dmg"
BODY = b"x" * (3 * 1024 * 1024 + 17)


class _Response(io.BytesIO):
    """One answer of urlopen: status, headers and a body that may drop after ``drop_after`` bytes."""

    def __init__(self, body, status=200, drop_after=None):
        super().__init__(body)
        self.status = status
        self.headers = {"Content-Length": str(len(body))}
        self._drop_after = drop_after

    def read(self, size=-1):
        if self._drop_after is not None and self.tell() >= self._drop_after:
            raise ConnectionResetError(errno.ECONNRESET, "reset")
        return super().read(size)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Fresh(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.downloads = Path(tmp.name)
        for target, value in (
            ("downloads_dir", lambda: self.downloads),
            ("verify", lambda path, version: True),
            ("_open", lambda path: True),
            ("_mark_downloaded", lambda path: None),
            ("_keep_awake", lambda: None),
        ):
            p = patch.object(update_download, target, side_effect=value)
            self.addCleanup(p.stop)
            setattr(self, target.strip("_"), p.start())
        sleep = patch("aso.update_download.time.sleep")
        sleep.start()
        self.addCleanup(sleep.stop)
        update_download._state.clear()
        update_download._state["phase"] = "idle"
        self.addCleanup(update_download._state.clear)

    def run_download(self, responses):
        with patch("aso.update_download.urllib.request.urlopen", side_effect=responses) as urlopen:
            update_download._set(phase="downloading", version="9.9.0", received=0, total=0)
            update_download._run(DMG, "9.9.0")
        return urlopen

    @property
    def final(self):
        return self.downloads / "RespectASO-9.9.0-macOS.dmg"


class DownloadTest(_Fresh):
    def test_the_file_lands_in_downloads_is_checked_and_opened(self):
        self.run_download([_Response(BODY)])
        self.assertEqual(self.final.read_bytes(), BODY)
        self.assertEqual([p.name for p in self.downloads.iterdir()], [self.final.name])
        self.verify.assert_called_once_with(self.final, "9.9.0")
        self.open.assert_called_once_with(self.final)
        self.mark_downloaded.assert_called_once_with(self.final)
        self.assertEqual(update_download.status()["phase"], "ready")

    def test_a_copy_already_in_downloads_that_passes_the_check_is_used(self):
        self.final.write_bytes(b"from the browser")
        urlopen = self.run_download([_Response(BODY)])
        urlopen.assert_not_called()
        self.assertEqual(self.final.read_bytes(), b"from the browser")
        self.open.assert_called_once_with(self.final)

    def test_a_copy_that_fails_the_check_is_never_replaced(self):
        self.final.write_bytes(b"something else")
        self.verify.side_effect = lambda path, version: path.read_bytes() == BODY
        self.run_download([_Response(BODY)])
        self.assertEqual(self.final.read_bytes(), b"something else")
        second = self.downloads / "RespectASO-9.9.0-macOS (2).dmg"
        self.assertEqual(second.read_bytes(), BODY)
        self.open.assert_called_once_with(second)

    def test_a_dropped_connection_carries_on_where_it_stopped(self):
        half = len(BODY) // 2
        kept = -(-half // update_download.CHUNK) * update_download.CHUNK  # whole chunks read before the drop
        rest = _Response(BODY[kept:], status=206)
        urlopen = self.run_download([_Response(BODY, drop_after=half), OSError("offline"), rest])
        self.assertEqual(self.final.read_bytes(), BODY)
        third = urlopen.call_args_list[2].args[0]
        self.assertTrue(third.get_header("Range").startswith("bytes="))

    def test_a_server_that_sends_the_whole_file_again_starts_over(self):
        half = len(BODY) // 2
        self.run_download([_Response(BODY, drop_after=half), _Response(BODY, status=200)])
        self.assertEqual(self.final.read_bytes(), BODY)

    def test_a_refusal_stops_at_once_and_leaves_no_file(self):
        refused = urllib.error.HTTPError(DMG, 404, "Not Found", {}, None)
        self.run_download([refused])
        state = update_download.status()
        self.assertEqual(state["phase"], "failed")
        self.assertIn("could not be downloaded", state["error"])
        self.assertEqual(list(self.downloads.iterdir()), [])
        self.open.assert_not_called()

    def test_a_server_error_is_tried_again(self):
        busy = urllib.error.HTTPError(DMG, 503, "Busy", {}, None)
        self.run_download([busy, busy, _Response(BODY)])
        self.assertEqual(self.final.read_bytes(), BODY)

    def test_a_full_disk_is_said_before_anything_is_written(self):
        with patch("aso.update_download.shutil.disk_usage") as usage:
            usage.return_value.free = 10
            self.run_download([_Response(BODY)])
        state = update_download.status()
        self.assertEqual(state["phase"], "failed")
        self.assertIn("free in Downloads", state["error"])
        self.assertEqual(list(self.downloads.iterdir()), [])

    def test_running_out_of_space_while_writing_is_said(self):
        with patch("builtins.open", side_effect=OSError(errno.ENOSPC, "No space left")):
            self.run_download([_Response(BODY)])
        self.assertIn("ran out of space", update_download.status()["error"])

    def test_a_file_that_fails_the_check_is_deleted(self):
        self.verify.side_effect = lambda path, version: False
        self.run_download([_Response(BODY)])
        self.assertEqual(update_download.status()["phase"], "failed")
        self.assertFalse(self.final.exists())
        self.open.assert_not_called()

    def test_no_network_for_a_long_time_stops_with_a_plain_line(self):
        with patch("aso.update_download.time.monotonic", side_effect=[0, 0, 10_000, 10_000]):
            self.run_download([OSError("offline"), OSError("offline")])
        self.assertIn("no answer for a long time", update_download.status()["error"])

    def test_progress_is_reported_in_percent(self):
        update_download._set(phase="downloading", version="9.9.0", total=200, received=50)
        self.assertEqual(update_download.status()["percent"], 25)
        self.assertNotIn("path", update_download.status())


@override_settings(VERSION="9.8.0", IS_NATIVE_APP=True)
class StartTest(_Fresh):
    def offer(self, **extra):
        answer = {"update_available": True, "latest": "9.9.0", "download_url": DMG, **extra}
        return patch("aso.update_download.update_check.check_for_update", return_value=answer)

    def test_only_the_offered_dmg_is_fetched(self):
        with self.offer(), patch("aso.update_download.threading.Thread") as thread:
            state = update_download.start()
        self.assertEqual(state["phase"], "downloading")
        self.assertEqual(thread.call_args.kwargs["args"], (DMG, "9.9.0"))

    def test_nothing_to_download_without_an_offer(self):
        with self.offer(update_available=False), patch("aso.update_download.threading.Thread") as thread:
            state = update_download.start()
        self.assertEqual(state["phase"], "failed")
        thread.assert_not_called()

    def test_a_second_click_does_not_start_a_second_download(self):
        with self.offer(), patch("aso.update_download.threading.Thread") as thread:
            update_download.start()
            update_download.start()
        self.assertEqual(thread.call_count, 1)

    def test_a_click_once_ready_opens_the_file_again(self):
        self.final.write_bytes(b"dmg")
        update_download._set(phase="ready", version="9.9.0", path=str(self.final))
        with self.offer(), patch("aso.update_download.threading.Thread") as thread:
            update_download.start()
        thread.assert_not_called()
        self.open.assert_called_once_with(self.final)


@override_settings(VERSION="9.8.0", IS_NATIVE_APP=True)
class ViewTest(_Fresh):
    def test_outside_the_mac_app_there_is_nothing_to_download(self):
        self.assertEqual(self.client.post(reverse("aso:update_download")).status_code, 404)
        self.assertEqual(self.client.get(reverse("aso:update_download")).status_code, 404)

    def test_in_the_mac_app_post_starts_and_get_reports(self):
        desktop_bridge.register_backend(FakeBackend())
        self.addCleanup(desktop_bridge.unregister_backend)
        with patch("aso.update_download.start", return_value={"phase": "downloading", "percent": 0}):
            self.assertEqual(self.client.post(reverse("aso:update_download")).json()["phase"], "downloading")
        self.assertEqual(self.client.get(reverse("aso:update_download")).json()["phase"], "idle")


class BarTest(TestCase):
    """The bar never sends the person to GitHub or to the browser for the update."""

    def test_download_and_notes_stay_in_the_app(self):
        for template in ("aso/templates/aso/base.html", "_public_overrides/aso/templates/aso/base.html"):
            path = Path(__file__).resolve().parents[2] / template
            if not path.exists():
                continue  # the open source edition carries its own copy as aso/templates/aso/base.html
            html = path.read_text(encoding="utf-8")
            banner = html[html.index('id="update-banner"'):html.index('id="update-check-error"')]
            self.assertNotIn("GitHub", banner, template)
            self.assertNotIn('target="_blank"', banner, template)
            self.assertIn("{% url 'aso:whats_new' %}", banner, template)
            self.assertIn('<button type="button" id="update-download-btn"', banner, template)


@override_settings(VERSION="9.8.0", IS_NATIVE_APP=True)
class WhatsNewTest(TestCase):
    """The bar's "Every release on What's New" leads to the version on offer, above the history."""

    def answer(self, **extra):
        offer = {"update_available": True, "latest": "9.9.0", "release_notes": "## New\n- A thing", **extra}
        return patch("aso.views.update_check.stored_update", return_value=offer)

    def test_the_version_on_offer_leads_the_page(self):
        with self.answer():
            html = self.client.get(reverse("aso:whats_new")).content.decode()
        self.assertIn("v9.9.0", html)
        self.assertIn("Available", html)
        self.assertIn('id="available-notes-data"', html)
        self.assertLess(html.index("v9.9.0"), html.index("Current"))
        self.assertNotIn("github.com", html[html.index("page-lead"):html.index("Current")])

    def test_without_an_offer_the_page_shows_the_history_only(self):
        with self.answer(update_available=False):
            html = self.client.get(reverse("aso:whats_new")).content.decode()
        self.assertNotIn('id="available-notes-data"', html)


@override_settings(VERSION="9.8.0", IS_NATIVE_APP=True)
class StoredUpdateTest(TestCase):
    def test_what_s_new_reads_the_stored_answer_and_calls_nothing(self):
        import json

        with tempfile.TemporaryDirectory() as tmp, override_settings(DATA_DIR=Path(tmp)):
            answer = {"version": "9.9.0", "release_url": "", "download_url": DMG, "notes": "- A thing"}
            (Path(tmp) / "update_check.json").write_text(json.dumps({"answer": answer}))
            with patch("aso.update_check.urllib.request.urlopen") as urlopen:
                html = self.client.get(reverse("aso:whats_new")).content.decode()
            urlopen.assert_not_called()
        self.assertIn("v9.9.0", html)
