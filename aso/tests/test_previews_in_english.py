"""The sample pictures of what a feature does are in English, as the app is, except the one review
that shows a reply drafted in its reviewer's language, beside one in English (owner, 2026-12-18: a
lone German review read as the app being in German; two examples, one per language, show the
feature). Covers the free edition's previews and the Mac app's Google Play samples."""

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from aso import play_preview, store_preview

# A letter English does not use (ä, é, ñ, ß and the like) or a word another language gives away.
LETTER = re.compile(r"[\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f]")    # no IGNORECASE: it would fold s and i in
WORD = re.compile(r"\b(?:danke|und|der|die|das|merci|gracias|est|una)\b", re.IGNORECASE)


def _foreign(text):
    return LETTER.search(text) or WORD.search(text)


TEMPLATES = ("store_preview.html", "play_store_preview.html", "play_keywords_preview.html",
             "play_rivals_preview.html")


def _strings(value):
    if isinstance(value, dict) and value.get("language", "English") != "English":
        return                                 # the review that shows another language, labelled so
    if isinstance(value, tuple) and len(value) == 7 and value[-1] != "English":
        return                                 # store_preview.SAMPLE_REVIEWS: (..., the reply's language)
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (tuple, list)):
        for item in value:
            yield from _strings(item)


class PreviewsInEnglishTest(SimpleTestCase):
    def test_the_sample_data_is_english(self):
        for module in (store_preview, play_preview):
            for name in dir(module):
                if name.startswith("SAMPLE"):
                    for text in _strings(getattr(module, name)):
                        with self.subTest(sample=f"{module.__name__}.{name}", text=text):
                            self.assertIsNone(_foreign(text))

    def test_the_templates_are_english(self):
        folder = Path(settings.BASE_DIR) / "aso" / "templates" / "aso"
        for name in TEMPLATES:
            text = re.sub(r"\{%.*?%\}|\{\{.*?\}\}", "", (folder / name).read_text(), flags=re.DOTALL)
            with self.subTest(template=name):
                self.assertIsNone(_foreign(text))


class ReviewsShowTwoLanguagesTest(SimpleTestCase):
    def test_each_review_sample_has_one_english_and_one_german_reply(self):
        self.assertEqual([r[-1] for r in store_preview.SAMPLE_REVIEWS], ["English", "German"])
        self.assertEqual([r["language"] for r in play_preview.SAMPLE_REVIEWS], ["English", "German"])

    def test_each_reply_says_its_language(self):
        folder = Path(settings.BASE_DIR) / "aso" / "templates" / "aso"
        for name in ("store_preview.html", "play_store_preview.html"):
            with self.subTest(template=name):
                self.assertIn("Your reply, drafted in {{ r.language }}", (folder / name).read_text())
