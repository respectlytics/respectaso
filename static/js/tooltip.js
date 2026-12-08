/*
 * The one tooltip of the app (.github/instructions/tooltips.instructions.md).
 *
 * Every hover tip in RespectASO is drawn here, in one element on <body>,
 * positioned fixed, so it escapes overflow containers and scrolling tables
 * and is always shown whole inside the window: above the element when it
 * fits, below when it does not, and clamped to the window otherwise. Its look
 * is the .tip-box class (static/css/tailwind.source.css) and nothing else.
 *
 * What a tip says comes from the element under the pointer:
 *   data-tip="text"         plain text.
 *   data-tip-rich           the nodes of its <template data-tip-body> child,
 *                           cloned (headings, rows, notes: .tip-title,
 *                           .tip-note), never HTML rebuilt from a string.
 *   title="text"            taken over on hover: it becomes data-tip and the
 *                           attribute goes, so the system's own tooltip, in
 *                           another style, never shows. An element with no
 *                           name of its own keeps the text as its aria-label.
 * A chart that reads the point under the pointer uses the same tip through
 * window.Tooltip.follow(x, y, nodes, chartElement) and window.Tooltip.hide().
 * aso/tests/test_tooltips.py fails on a hover popover drawn any other way.
 *
 * The tooltip never catches the mouse, and it belongs to one element only.
 * It used to be hoverable, to stay open while the mouse travelled onto it.
 * On a short, filtered table a row's tooltip opened over the rows below, and
 * pointing at one of those landed on the tooltip, so it kept showing the
 * first row's text: "ranks #2" over a row that ranks #14 (2026-09-23). Now
 * whatever is under the pointer gets its own tooltip, and a tooltip closes
 * as soon as its element is gone or the page scrolls under it.
 */
(function () {

    const TRIGGER = '[data-tip], [data-tip-rich], [title]';

    const tip = document.createElement('div');
    tip.className = 'tip-box';
    tip.setAttribute('role', 'tooltip');
    tip.style.display = 'none';
    tip.style.pointerEvents = 'none';  // the element underneath stays hoverable
    document.body.appendChild(tip);

    let hideTimeout = null;
    let current = null;  // the element the tooltip belongs to
    let anchor = null;   // where that element was when the tooltip opened

    // A title becomes the tooltip's text, and leaves so the system's own
    // tooltip never opens beside ours. Read again on every hover: a script
    // that sets a new title later still gets it shown.
    function takeTitle(el) {
        if (!el.hasAttribute('title')) return;
        const text = el.getAttribute('title');
        el.removeAttribute('title');
        if (!text) return;
        if (!el.hasAttribute('data-tip-rich')) el.setAttribute('data-tip', text);
        if (!el.hasAttribute('aria-label') && !el.textContent.trim()) el.setAttribute('aria-label', text);
    }

    // An open modal dialog sits in the top layer, above everything on
    // <body>: a tip for something inside one lives inside that dialog.
    function host(el) {
        const dialog = el && el.closest ? el.closest('dialog[open]') : null;
        const parent = dialog || document.body;
        if (tip.parentNode !== parent) parent.appendChild(tip);
    }

    function fill(el) {
        tip.textContent = '';
        if (el.hasAttribute('data-tip-rich')) {
            const body = el.querySelector(':scope > template[data-tip-body]');
            if (body) tip.appendChild(body.content.cloneNode(true));
            return tip.childNodes.length > 0;
        }
        const text = el.getAttribute('data-tip') || '';
        tip.textContent = text;
        return text.length > 0;
    }

    function place(el) {
        const margin = 8;
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        const rect = el.getBoundingClientRect();
        anchor = { top: rect.top, left: rect.left };
        // Never taller or wider than the window: a long tip scrolls inside
        // itself rather than running off the edge.
        tip.style.maxHeight = (vh - 2 * margin) + 'px';
        tip.style.maxWidth = Math.min(320, vw - 2 * margin) + 'px';
        const box = tip.getBoundingClientRect();

        // Vertical: above, else below, else the side with more room, clamped.
        let top = rect.top - box.height - margin;
        if (top < margin) {
            const below = rect.bottom + margin;
            if (below + box.height <= vh - margin) {
                top = below;
            } else if (vh - rect.bottom >= rect.top) {
                top = Math.max(margin, vh - box.height - margin);
            } else {
                top = margin;
            }
        }

        // Horizontal: centred on the element, clamped to the window.
        let left = rect.left + rect.width / 2 - box.width / 2;
        if (left + box.width > vw - margin) left = vw - box.width - margin;
        if (left < margin) left = margin;

        tip.style.top = top + 'px';
        tip.style.left = left + 'px';
    }

    function show(e) {
        // Capturing mouseenter/focusin also fire with the document itself as
        // target (cursor entering the window), which has no .closest().
        if (!(e.target instanceof Element)) return;
        const el = e.target.closest(TRIGGER);
        if (!el) return;
        takeTitle(el);
        if (!fill(el)) return;
        host(el);
        clearTimeout(hideTimeout);
        current = el;
        tip.style.opacity = '0';
        tip.style.display = 'block';
        place(el);
        requestAnimationFrame(() => { if (current === el) tip.style.opacity = '1'; });
    }

    function hideNow() {
        clearTimeout(hideTimeout);
        current = null;
        tip.style.opacity = '0';
        tip.style.display = 'none';
    }

    function hideSoon(e) {
        // Leaving a child of the element keeps the tooltip; leaving the
        // element itself closes it after a short grace, which a move onto
        // the next element cancels (show() clears the timer).
        if (e && e.target instanceof Element && current && e.target !== current) return;
        clearTimeout(hideTimeout);
        hideTimeout = setTimeout(() => {
            current = null;
            tip.style.opacity = '0';
            setTimeout(() => { if (!current) tip.style.display = 'none'; }, 150);
        }, 100);
    }

    // Beside the pointer (a chart's reading of the day under it): to the
    // right when it fits, else to the left, centred on the pointer's height,
    // always inside the window.
    function follow(x, y, nodes, within) {
        clearTimeout(hideTimeout);
        current = null;
        tip.textContent = '';
        tip.appendChild(nodes);
        host(within);
        tip.style.display = 'block';
        const margin = 8;
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        tip.style.maxHeight = (vh - 2 * margin) + 'px';
        tip.style.maxWidth = Math.min(320, vw - 2 * margin) + 'px';
        const box = tip.getBoundingClientRect();
        let left = x + 16;
        if (left + box.width > vw - margin) left = x - 16 - box.width;
        left = Math.max(margin, Math.min(vw - box.width - margin, left));
        const top = Math.max(margin, Math.min(vh - box.height - margin, y - box.height / 2));
        tip.style.left = left + 'px';
        tip.style.top = top + 'px';
        tip.style.opacity = '1';
    }

    window.Tooltip = { follow: follow, hide: hideNow };

    document.addEventListener('mouseenter', show, true);
    document.addEventListener('mouseleave', hideSoon, true);
    document.addEventListener('focusin', show, true);
    document.addEventListener('focusout', hideSoon, true);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && current) hideNow(); });
    // A tooltip never outlives its element or its place: the table it
    // belonged to was replaced (filtering, sorting and paging swap it in
    // place), or the page moved under it.
    // Only when its own element moved: a scroll elsewhere on the page (a
    // progress log, another panel) leaves it alone.
    document.addEventListener('scroll', () => {
        if (!current || !anchor) return;
        const rect = current.getBoundingClientRect();
        if (Math.abs(rect.top - anchor.top) > 1 || Math.abs(rect.left - anchor.left) > 1) hideNow();
    }, true);
    window.addEventListener('resize', () => { if (current) hideNow(); });
    new MutationObserver(() => {
        if (current && !current.isConnected) hideNow();
    }).observe(document.body, { childList: true, subtree: true });
})();
