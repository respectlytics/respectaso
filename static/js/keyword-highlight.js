/**
 * keyword-highlight.js - the ONE client-side keyword highlighter for app
 * titles in competitor lists (Dashboard search results, Opportunity).
 *
 * Server-side counterpart: highlight_keyword in aso/templatetags/aso_tags.py.
 * The two MUST emit identical HTML (aso/tests/test_keyword_highlight.py runs
 * this file under node and compares the output with the Django filter).
 *
 * Tiers: the exact phrase, or its run-together spelling ("ScrollLess" for
 * "scroll less") -> green; all words present but scattered -> amber; only
 * some words -> slate. Touching highlights are merged into ONE mark, so a
 * run-together word is never drawn as two padded chips that read like two
 * separate words.
 */
(function (global) {
    'use strict';

    const CLS_EXACT = 'bg-green-500/25 text-green-300 rounded px-0.5';
    const CLS_ALL   = 'bg-amber-500/25 text-amber-300 rounded px-0.5';
    const CLS_PART  = 'bg-slate-400/20 text-slate-300 rounded px-0.5';

    // Same characters as django.utils.html.escape, so both renderers agree.
    function escHtml(s) {
        return String(s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#x27;');
    }

    function escRe(s) {
        return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }

    // Run-together spelling of a multi-word keyword ("scroll less" ->
    // "scrollless"); single words have none. Twin of services.compound_form.
    function compoundForm(words) {
        return words.length > 1 ? words.join('') : '';
    }

    // Names matched as aso.words.fold matches them: lowercase, the accents
    // of Latin and Greek letters gone (chosen by code point, as there), ß as
    // "ss" and ς as σ. Every other script keeps its marks.
    const FOLDED_RANGES = [[0x0041, 0x024F], [0x1E00, 0x1EFF], [0x0370, 0x03FF], [0x1F00, 0x1FFF]];
    const FOLD_SPELLINGS = { '\u00df': 'ss', '\u03c2': '\u03c3' };
    const MARK = /^\p{M}$/u;

    function foldsMarks(ch) {
        const code = ch.codePointAt(0);
        return FOLDED_RANGES.some(([lo, hi]) => code >= lo && code <= hi);
    }

    // Twin of aso.words.fold_with_origin: the folded text, and for each of
    // its units where the character it came from starts and ends.
    function foldWithOrigin(text) {
        let folded = '';
        const starts = [];
        const ends = [];
        let base = '';
        for (let i = 0; i < text.length;) {
            const ch = String.fromCodePoint(text.codePointAt(i));
            const end = i + ch.length;
            let piece;
            if (MARK.test(ch)) {
                piece = base && foldsMarks(base) ? '' : ch;
            } else {
                let decomposed = ch.normalize('NFD');
                base = String.fromCodePoint(decomposed.codePointAt(0));
                if (foldsMarks(base)) decomposed = Array.from(decomposed).filter(c => !MARK.test(c)).join('');
                piece = Array.from(decomposed.toLowerCase()).map(c => FOLD_SPELLINGS[c] || c).join('').normalize('NFC');
            }
            for (let k = 0; k < piece.length; k++) { starts.push(i); ends.push(end); }
            folded += piece;
            i = end;
        }
        return { folded, starts, ends };
    }

    function fold(text) {
        return foldWithOrigin(text).folded;
    }

    // Twin of aso.words.origin_span: the written span a folded span came
    // from, marks that folded away after its last letter included.
    function originSpan(text, map, start, end) {
        const first = map.starts[start];
        let last = map.ends[end - 1];
        while (last < text.length && MARK.test(String.fromCodePoint(text.codePointAt(last)))
               && (end >= map.starts.length || map.starts[end] > last)) {
            last += String.fromCodePoint(text.codePointAt(last)).length;
        }
        return [first, last];
    }

    // Twin of aso.words.stands_alone: no word character touches the span.
    const WORD_CHAR = /^[\p{L}\p{M}\p{N}]$/u;
    function standsAlone(text, start, end) {
        const before = start > 0 ? text[start - 1] : '';
        const after = end < text.length ? text[end] : '';
        return !(before && WORD_CHAR.test(before)) && !(after && WORD_CHAR.test(after));
    }

    // [start, end] of the compound where it starts a word of the folded title.
    function compoundSpan(folded, compound) {
        if (!compound) return null;
        // The words of aso/words.py: letters, combining marks, digits.
        const wordRe = /[\p{L}\p{M}\p{N}]+/gu;
        let m;
        while ((m = wordRe.exec(folded)) !== null) {
            if (m[0].startsWith(compound)) {
                return [m.index, m.index + compound.length];
            }
        }
        return null;
    }

    function allSpans(title, re) {
        const spans = [];
        let m;
        while ((m = re.exec(title)) !== null) {
            if (m[0] === '') { re.lastIndex++; continue; }
            spans.push([m.index, m.index + m[0].length]);
        }
        return spans;
    }

    function renderMarks(title, spans, cls) {
        const merged = [];
        spans.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]).forEach(([start, end]) => {
            const last = merged[merged.length - 1];
            if (last && start <= last[1]) last[1] = Math.max(last[1], end);
            else merged.push([start, end]);
        });
        let out = '';
        let pos = 0;
        merged.forEach(([start, end]) => {
            out += escHtml(title.slice(pos, start))
                + '<mark class="' + cls + '">' + escHtml(title.slice(start, end)) + '</mark>';
            pos = end;
        });
        return out + escHtml(title.slice(pos));
    }

    function highlightKeyword(title, keyword) {
        if (!title) return '';
        const titleStr = String(title);
        if (!keyword) return escHtml(titleStr);
        const typed = String(keyword).trim().split(/\s+/).filter(Boolean);
        if (!typed.length) return escHtml(titleStr);

        // Matched as aso.words.has_phrase matches names: as spelled, inside
        // a word too, and accents aside only as whole words.
        const map = foldWithOrigin(titleStr);
        const folded = map.folded;
        const found = word => allSpans(folded, new RegExp(escRe(fold(word)), 'gu'))
            .filter(([s, e]) => {
                const [ws, we] = originSpan(titleStr, map, s, e);
                return titleStr.slice(ws, we).toLowerCase() === word.toLowerCase() || standsAlone(folded, s, e);
            })
            .map(([s, e]) => originSpan(titleStr, map, s, e));

        if (typed.length > 1) {
            const spans = found(typed.join(' '));
            if (spans.length) return renderMarks(titleStr, spans, CLS_EXACT);
        }

        const compound = compoundSpan(folded, compoundForm(typed.map(fold)));
        if (compound) return renderMarks(titleStr, [originSpan(titleStr, map, compound[0], compound[1])], CLS_EXACT);

        const perWord = typed.map(found);
        const spans = [].concat(...perWord);
        if (!spans.length) return escHtml(titleStr);
        const present = perWord.filter(w => w.length).length;
        let cls;
        if (typed.length === 1) cls = CLS_EXACT;
        else if (present === typed.length) cls = CLS_ALL;
        else cls = CLS_PART;
        return renderMarks(titleStr, spans, cls);
    }

    global.highlightKeyword = highlightKeyword;
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = { highlightKeyword };
    }
})(typeof window !== 'undefined' ? window : globalThis);
