"""The toolbar opens a page from inside the page, so the pages fade into each other instead
of the window blanking between them (owner, 2026-12-16: "everything blinks")."""
from unittest import TestCase, mock, skipUnless

try:
    from desktop import native_chrome
except ImportError:  # not on a Mac
    native_chrome = None


@skipUnless(native_chrome, "the Mac app's chrome needs AppKit")
class OpenInPageTest(TestCase):
    def test_a_section_opens_as_a_link_in_the_page_would(self):
        window = mock.Mock()
        native_chrome._open_in_page(window, "http://127.0.0.1:8123/pro/store/reviews/")
        window.evaluate_js.assert_called_once_with('window.location.assign("http://127.0.0.1:8123/pro/store/reviews/")')
        window.load_url.assert_not_called()

    def test_with_no_page_to_run_it_the_page_is_loaded(self):
        window = mock.Mock()
        window.evaluate_js.side_effect = RuntimeError("no page")
        native_chrome._open_in_page(window, "http://127.0.0.1:8123/apps/")
        window.load_url.assert_called_once_with("http://127.0.0.1:8123/apps/")
