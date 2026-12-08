"""Every tooltip in the app is the one tooltip: one look, always whole inside the window.

Reported 2026-12-08: in the Simulator's Suggested Metadata, the Popularity
tooltip of a row near the top of the table was cut in half by the table's own
scroll box, and it looked different from the Opportunity column's tooltip
beside it. Popularity, Downloads, Source and the difficulty tiles drew their
own popovers inside the table; the rest used static/js/tooltip.js; buttons
used the system's own title tooltip, a third look.

Now static/js/tooltip.js draws every one (.github/instructions/tooltips.instructions.md).
The first test fails on a tooltip drawn any other way; the second runs the
engine under node with a small fake page and checks that a tip near any edge
of the window, inside a dialog, or taken over from a title, is shown whole.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "static" / "js" / "tooltip.js"

# A box that appears on hover by itself: the parent's hover shows it (Tailwind
# group-hover or peer-hover), or an SVG <title>, which the system draws.
HOVER_BOX = re.compile(
    r"(group|peer)-hover(/[\w-]+)?:(block|flex|grid|inline|inline-block|inline-flex|visible|opacity-100)\b"
)
SVG_TITLE = re.compile(r"<title>")

# Each allowance names its reason, and must still match something.
ALLOWED = {
    # A hint inside the card itself ("click to filter"), not a box over the page.
    ("aso/templates/aso/_app_summary.html", "click to filter"),
    # The page's own <title> in the head, not a tooltip.
    ("aso/error_views.py", "<title>Something went wrong</title>"),
    # Reads a fetched page's <title> to name an app, draws nothing.
    ("aso_pro/templates/aso_pro/ai_competitor.html", "match(/<title>"),
    ("aso_pro/templates/aso_pro/ai_researcher.html", "match(/<title>"),
    ("aso_pro/templates/aso_pro/simulator.html", "match(/<title>"),
}
HEAD_TITLE = re.compile(r"<title>\s*(\{[{%]|RespectASO)")


def _sources():
    folders = ["aso", "aso_pro", "licensing", "llm_providers", "core", "_public_overrides", "static/js"]
    for folder in folders:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.suffix not in {".html", ".js", ".py"} or "tests" in path.parts or "migrations" in path.parts:
                continue
            if path.name == "tailwind.css":
                continue
            yield path


class OneTooltipTest(SimpleTestCase):
    def test_no_tooltip_is_drawn_outside_the_engine(self):
        found, used = [], set()
        for path in _sources():
            rel = path.relative_to(ROOT).as_posix()
            if rel == "static/js/tooltip.js":
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                hits = HOVER_BOX.search(line) or (SVG_TITLE.search(line) and not HEAD_TITLE.search(line))
                if not hits:
                    continue
                allowance = next(((f, s) for f, s in ALLOWED if f == rel and s in line), None)
                if allowance:
                    used.add(allowance)
                    continue
                found.append(f"{rel}:{number}: {line.strip()[:120]}")
        self.assertEqual(found, [], "A tooltip drawn outside static/js/tooltip.js: use data-tip, data-tip-rich "
                                    "with a <template data-tip-body>, or title.\n" + "\n".join(found))
        # The free edition has no aso_pro: an allowance for a file it lacks excuses nothing there.
        present = {a for a in ALLOWED if (ROOT / a[0]).exists()}
        self.assertEqual(present - used, set(), "An allowance in this test no longer excuses anything.")

    def test_the_look_lives_in_one_place(self):
        css = (ROOT / "static/css/tailwind.source.css").read_text(encoding="utf-8")
        self.assertTrue(".tip-box {" in css, "The tooltip's look is defined in tailwind.source.css.")
        users = [p.relative_to(ROOT).as_posix() for p in _sources() if "tip-box" in p.read_text(encoding="utf-8")]
        self.assertEqual(users, ["static/js/tooltip.js"], "Only the engine wears the tooltip's look.")
        bases = [ROOT / b for b in ("aso/templates/aso/base.html", "_public_overrides/aso/templates/aso/base.html")]
        for base in [b for b in bases if b.exists()]:
            self.assertIn("js/tooltip.js", base.read_text(encoding="utf-8"), base)


# A fake page with what tooltip.js touches. Element boxes are set by hand; the
# tip's own box is TIP_W x TIP_H wherever its style puts it.
HARNESS = r"""
const VW = 1440, VH = 900;
let TIP_W = 300, TIP_H = 200;
class Node_ {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.children = []; this.parentNode = null; this.style = {};
                     this.box = {top: 0, left: 0, width: 10, height: 10}; this.text = ''; }
  get childNodes() { return this.children; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === document; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  removeAttribute(k) { delete this.attrs[k]; }
  appendChild(c) {
    if (c.tag === '#fragment') { c.children.slice().forEach(x => this.appendChild(x)); return c; }
    if (c.parentNode) c.parentNode.children.splice(c.parentNode.children.indexOf(c), 1);
    c.parentNode = this; this.children.push(c); return c;
  }
  set textContent(v) { this.children.forEach(c => c.parentNode = null); this.children = []; this.text = String(v); }
  get textContent() { return this.text + this.children.map(c => c.textContent).join(''); }
  matches(sel) {
    return sel.split(',').map(s => s.trim()).some(s => {
      const m = s.match(/^(\w+)?(?:\[([\w-]+)\])?$/);
      return (!m[1] || m[1] === this.tag) && (!m[2] || this.hasAttribute(m[2]));
    });
  }
  closest(sel) { let n = this; while (n && n.tag !== '#document') { if (n.matches(sel)) return n; n = n.parentNode; } return null; }
  querySelector(sel) { return this.children.find(c => c.tag === 'template' && c.hasAttribute('data-tip-body')) || null; }
  getBoundingClientRect() {
    if (this.attrs.class === 'tip-box') {
      const top = parseFloat(this.style.top) || 0, left = parseFloat(this.style.left) || 0;
      return {top, left, width: TIP_W, height: TIP_H, bottom: top + TIP_H, right: left + TIP_W};
    }
    const b = this.box; return {top: b.top, left: b.left, width: b.width, height: b.height,
                                 bottom: b.top + b.height, right: b.left + b.width};
  }
  set className(v) { this.attrs.class = v; }
}
global.Element = Node_;
const handlers = {};
global.document = new Node_('#document');
document.body = document.appendChild(new Node_('body'));
document.createElement = tag => new Node_(tag);
document.addEventListener = (type, fn) => { (handlers[type] = handlers[type] || []).push(fn); };
global.window = {innerWidth: VW, innerHeight: VH, addEventListener: () => {}};
global.requestAnimationFrame = fn => fn();
global.MutationObserver = class { observe() {} };
require(ENGINE_PATH);
const tip = document.body.children[0];
const fire = (type, target) => (handlers[type] || []).forEach(fn => fn({target}));
function trigger(attrs, box, parent) {
  const el = new Node_('span'); Object.assign(el.attrs, attrs); el.box = box; (parent || document.body).appendChild(el); return el;
}
function where() {
  const r = tip.getBoundingClientRect();
  return {top: r.top, left: r.left, bottom: r.bottom, right: r.right, shown: tip.style.display === 'block',
          inside: r.top >= 8 && r.left >= 8 && r.bottom <= VH - 8 && r.right <= VW - 8};
}
const out = {};
// The owner's case: a row near the top of the window, then the last row at its bottom.
out.topRow = (fire('mouseenter', trigger({'data-tip': 'x'}, {top: 120, left: 1000, width: 40, height: 20})), where());
out.bottomRow = (fire('mouseenter', trigger({'data-tip': 'x'}, {top: 870, left: 1000, width: 40, height: 20})), where());
out.rightEdge = (fire('mouseenter', trigger({'data-tip': 'x'}, {top: 500, left: 1420, width: 16, height: 16})), where());
out.leftEdge = (fire('mouseenter', trigger({'data-tip': 'x'}, {top: 500, left: 2, width: 16, height: 16})), where());
TIP_H = 600;
out.tallNearMiddle = (fire('mouseenter', trigger({'data-tip': 'x'}, {top: 420, left: 700, width: 40, height: 20})), where());
TIP_H = 200;
// A title is taken over: our tip shows it, the system's never does.
const icon = trigger({title: 'Copy keyword'}, {top: 400, left: 400, width: 16, height: 16});
fire('mouseenter', icon);
out.title = {text: tip.textContent, left: icon.getAttribute('title'), tip: icon.getAttribute('data-tip'),
             label: icon.getAttribute('aria-label')};
// A rich tip clones its template's nodes.
const rich = trigger({'data-tip-rich': ''}, {top: 400, left: 400, width: 30, height: 16});
const tpl = new Node_('template'); tpl.setAttribute('data-tip-body', '');
const frag = new Node_('#fragment'); const p = new Node_('p'); p.text = 'Est. daily downloads'; frag.children.push(p);
tpl.content = {cloneNode: () => { const f = new Node_('#fragment'); const q = new Node_('p'); q.text = p.text; f.children.push(q); return f; }};
rich.appendChild(tpl);
fire('mouseenter', rich);
out.rich = tip.textContent;
// Inside an open dialog, the tip lives in that dialog, above its backdrop.
const dialog = document.body.appendChild(new Node_('dialog')); dialog.setAttribute('open', '');
fire('mouseenter', trigger({'data-tip': 'in a dialog'}, {top: 300, left: 300, width: 20, height: 20}, dialog));
out.dialogHost = tip.parentNode === dialog;
fire('mouseenter', trigger({'data-tip': 'outside'}, {top: 300, left: 300, width: 20, height: 20}));
out.bodyHost = tip.parentNode === document.body;
// A chart's reading follows the pointer and stays inside the window.
const chart = document.body.appendChild(new Node_('svg'));
window.Tooltip.follow(1430, 890, new Node_('#fragment'), chart);
out.follow = where();
console.log(JSON.stringify(out));
"""


class TheEngineShowsEveryTipWholeTest(SimpleTestCase):
    def test_tips_stay_inside_the_window(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        script = HARNESS.replace("ENGINE_PATH", json.dumps(str(ENGINE)))
        done = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        for case in ("topRow", "bottomRow", "rightEdge", "leftEdge", "tallNearMiddle", "follow"):
            self.assertTrue(out[case]["shown"], case)
            self.assertTrue(out[case]["inside"], f"{case}: {out[case]}")
        self.assertLess(out["bottomRow"]["bottom"], 870, "The last row's tip opens above it.")
        self.assertGreater(out["topRow"]["top"], 0)
        self.assertEqual(out["title"], {"text": "Copy keyword", "left": None, "tip": "Copy keyword",
                                        "label": "Copy keyword"})
        self.assertEqual(out["rich"], "Est. daily downloads")
        self.assertTrue(out["dialogHost"])
        self.assertTrue(out["bodyHost"])
