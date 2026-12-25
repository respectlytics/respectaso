"""Opening a newer RespectASO while an older one still runs in the menu bar
starts the newer one (desktop/main.py hand_over_to_running_instance).

Until 3.4.3 a second copy always brought the running one forward and quit.
Closing the window keeps the app in the menu bar, so after an update the old
version kept running, opening the new one only showed the old one again, and
its bar kept offering the update just installed. Now the lock file carries the
version, an older holder (or one from before versions were written) is asked
to quit and the newer copy takes its place; the same or a newer holder still
comes forward.

Imports desktop/main.py, which runs on Linux too: AppKit is faked here.
"""

import os
import plistlib
import subprocess
import sys
import tempfile
import textwrap
import types
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import reverse

from aso import desktop_bridge, update_check
from desktop import main

_HOLDER = textwrap.dedent("""
    import fcntl, os, sys, time
    handle = open(sys.argv[1], "a+")
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    handle.truncate(0)
    handle.write(sys.argv[2].replace("PID", str(os.getpid())))
    handle.flush()
    print("held", flush=True)
    time.sleep(60)
""")


class _FakeRunning:
    def __init__(self, process):
        self.process = process
        self.terminated = False

    def terminate(self):
        self.terminated = True
        self.process.terminate()
        return True

    def bundleURL(self):
        return None


class InstanceLockTest(SimpleTestCase):
    def setUp(self):
        self.data_dir = Path(tempfile.mkdtemp())

    def _hold(self, written):
        """Another process holds the lock, with this text ("PID" is its id)."""
        process = subprocess.Popen(
            [sys.executable, "-c", _HOLDER, str(self.data_dir / main.INSTANCE_LOCK), written],
            stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertEqual(process.stdout.readline().strip(), "held")
        return process

    def _appkit(self, running):
        appkit = types.ModuleType("AppKit")
        appkit.NSRunningApplication = mock.Mock()
        appkit.NSRunningApplication.runningApplicationWithProcessIdentifier_.return_value = running
        return mock.patch.dict(sys.modules, {"AppKit": appkit})

    def test_a_source_run_reads_its_version_from_settings(self):
        self.assertEqual(main.app_version(Path(main.__file__).resolve().parent.parent), settings.VERSION)

    def test_the_lock_file_carries_the_process_id_and_the_version(self):
        handle = main.acquire_instance_lock(self.data_dir, "3.5.0")
        self.addCleanup(handle.close)
        pid, version = main.lock_holder(self.data_dir)
        self.assertEqual(version, "3.5.0")
        self.assertEqual(pid, os.getpid())

    def test_which_running_copy_is_older(self):
        self.assertTrue(desktop_bridge.is_older("", "3.5.0"))  # written before versions were
        self.assertTrue(desktop_bridge.is_older("3.4.3", "3.5.0"))
        self.assertTrue(desktop_bridge.is_older("3.4.9", "3.4.10"))
        self.assertFalse(desktop_bridge.is_older("3.5.0", "3.5.0"))
        self.assertFalse(desktop_bridge.is_older("3.6.0", "3.5.0"))
        self.assertFalse(desktop_bridge.is_older("", ""))  # our own version unknown: never replace
        self.assertFalse(desktop_bridge.is_older("garbage", "3.5.0"))

    def test_an_older_running_copy_quits_and_the_newer_one_starts(self):
        process = self._hold("PID")  # a copy from before versions were written
        running = _FakeRunning(process)
        with self._appkit(running):
            handle = main.hand_over_to_running_instance(self.data_dir, "3.5.0")
        self.addCleanup(handle.close)
        self.assertTrue(running.terminated)
        self.assertEqual(main.lock_holder(self.data_dir)[1], "3.5.0")

    def test_the_same_or_a_newer_running_copy_comes_forward(self):
        for theirs in ("3.5.0", "3.6.0"):
            with self.subTest(theirs=theirs):
                process = self._hold(f"PID {theirs}")
                running = _FakeRunning(process)
                with self._appkit(running), self.assertRaises(SystemExit):
                    main.hand_over_to_running_instance(self.data_dir, "3.5.0")
                self.assertFalse(running.terminated)
                process.kill()
                process.wait()

    def test_a_copy_that_does_not_quit_is_brought_forward_not_forced(self):
        process = self._hold("PID 3.4.3")
        running = _FakeRunning(process)
        running.terminate = mock.Mock(return_value=False)  # it refuses to quit
        with self._appkit(running), mock.patch.object(main, "QUIT_WAIT_SECONDS", 0.5), \
                self.assertRaises(SystemExit):
            main.hand_over_to_running_instance(self.data_dir, "3.5.0")
        running.terminate.assert_called_once()
        self.assertIsNone(process.poll())  # still running: never killed


class NewerInstalledTest(SimpleTestCase):
    """A running copy that finds a newer one installed over it (the update was
    installed while it ran in the menu bar) offers Restart in its bar and
    starts the new one when opened, never the download of what is installed."""

    def _bundle(self, version):
        """A RespectASO.app on disk naming ``version``, with this process
        made to look as if it runs from it."""
        bundle = Path(tempfile.mkdtemp()) / "RespectASO.app"
        (bundle / "Contents" / "MacOS").mkdir(parents=True)
        self._write(bundle, version)
        patcher = mock.patch.multiple(
            sys, frozen=True, executable=str(bundle / "Contents" / "MacOS" / "RespectASO"), create=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return bundle

    def _write(self, bundle, version):
        with open(bundle / "Contents" / "Info.plist", "wb") as f:
            plistlib.dump({"CFBundleShortVersionString": version}, f)

    def test_outside_a_bundle_nothing_is_installed_over_it(self):
        self.assertEqual(desktop_bridge.newer_installed("3.4.3"), "")
        self.assertFalse(desktop_bridge.open_installed())

    def test_the_version_on_disk_is_read_afresh(self):
        bundle = self._bundle("3.4.3")
        self.assertEqual(desktop_bridge.newer_installed("3.4.3"), "")
        self._write(bundle, "3.5.0")  # the update replaces the bundle under the running copy
        self.assertEqual(desktop_bridge.newer_installed("3.4.3"), "3.5.0")
        self.assertEqual(main.app_version("."), "3.5.0")

    def test_the_bar_offers_restart_not_the_download(self):
        self._bundle("3.5.0")
        answer = {"version": "3.5.0", "release_url": "", "download_url": "", "notes": ""}
        with mock.patch.object(settings, "VERSION", "3.4.3"):
            payload = update_check._payload(answer)
        self.assertEqual(payload["installed"], "3.5.0")
        self.assertFalse(payload["update_available"])

    def test_a_release_newer_than_the_installed_one_is_still_offered(self):
        self._bundle("3.5.0")
        answer = {"version": "3.6.0", "release_url": "", "download_url": "", "notes": ""}
        with mock.patch.object(settings, "VERSION", "3.4.3"):
            self.assertTrue(update_check._payload(answer)["update_available"])

    def test_restart_starts_the_installed_copy(self):
        bundle = self._bundle("3.5.0")
        with mock.patch.object(settings, "VERSION", "3.4.3"), \
                mock.patch.dict(os.environ, {"RESPECTASO_DATA_DIR": ""}), \
                mock.patch.object(desktop_bridge.subprocess, "Popen") as popen:
            response = self.client.post(reverse("aso:restart_to_update"))
        self.assertEqual(response.json(), {"started": True})
        popen.assert_called_once_with(["/usr/bin/open", "-n", str(bundle.resolve())])

    def test_restart_does_nothing_when_nothing_newer_is_installed(self):
        self._bundle("3.4.3")
        with mock.patch.object(settings, "VERSION", "3.4.3"), \
                mock.patch.object(desktop_bridge.subprocess, "Popen") as popen:
            response = self.client.post(reverse("aso:restart_to_update"))
        self.assertEqual(response.json(), {"started": False})
        popen.assert_not_called()
        self.assertEqual(self.client.get(reverse("aso:restart_to_update")).status_code, 405)
