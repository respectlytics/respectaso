"""The steel palette (owner, 2026-12-22): the page keeps its colour, a card stands a clear
step above it, and a secondary button a clear step above the card, so neither a card nor a
button reads as part of what it sits on. Every step and every text pair is measured from the
tokens in tailwind.config.js, and the components draw only through them."""

import re
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
PAGE = "#0f172a"          # body bg-slate-900, unchanged
WHITE = "#ffffff"
SLATE_400 = "#94a3b8"     # card-lead, section-label, counts


def _luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _tokens():
    config = (ROOT / "tailwind.config.js").read_text()
    card = re.search(r'card: \{ DEFAULT: "(#[0-9a-f]{6})", edge: "(#[0-9a-f]{6})" \}', config)
    raised = re.search(r'raised: \{ DEFAULT: "(#[0-9a-f]{6})", edge: "(#[0-9a-f]{6})", hover: "(#[0-9a-f]{6})" \}', config)
    return {"card": card[1], "card_edge": card[2], "raised": raised[1], "raised_edge": raised[2], "raised_hover": raised[3]}


class PaletteTests(SimpleTestCase):
    def test_every_layer_is_a_clear_step(self):
        t = _tokens()
        self.assertGreaterEqual(ratio(t["card"], PAGE), 1.3, "a card against the page")
        self.assertGreaterEqual(ratio(t["raised"], t["card"]), 1.3, "a secondary button against its card")
        self.assertGreaterEqual(ratio(t["raised"], PAGE), 1.3, "a secondary button against the page")
        self.assertGreaterEqual(ratio(t["raised_edge"], t["card"]), 3.0, "a secondary button's edge on a card")
        self.assertGreaterEqual(ratio(t["raised_edge"], PAGE), 3.0, "a secondary button's edge on the page")

    def test_text_reads_on_every_ground(self):
        t = _tokens()
        self.assertGreaterEqual(ratio(SLATE_400, t["card"]), 4.5, "muted text on a card")
        for ground in ("raised", "raised_hover"):
            self.assertGreaterEqual(ratio(WHITE, t[ground]), 4.5, f"button text on {ground}")

    def test_components_draw_through_the_tokens(self):
        source = (ROOT / "static/css/tailwind.source.css").read_text()
        self.assertIn(".card { @apply bg-card border border-card-edge", source)
        self.assertRegex(source, r"\.btn-secondary \{ @apply [^}]*border-raised-edge bg-raised [^}]*hover:bg-raised-hover")

    def test_no_card_keeps_the_old_ground(self):
        old = []
        for folder in ("aso/templates", "aso_pro/templates", "static/js", "_public_overrides"):
            for path in (ROOT / folder).rglob("*"):
                if path.suffix in (".html", ".js") and "#1e293b" in path.read_text():
                    old.append(str(path.relative_to(ROOT)))
        self.assertEqual(old, [], "draw a card's ground with bg-card")
