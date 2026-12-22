/*
 * The way back after a jump (aso/back_link.py): a link in a page's content
 * that opens another page carries "back", the page it was clicked on, so a
 * page reached by a button such as Simulate this metadata says "Back to ..."
 * at its top left (the owner, 2026-10-02). The top bar carries nothing:
 * arriving there is no jump. A section's tabs, a store switch, an app picker
 * ([data-keep-back]) and a link to the same page with other choices keep the
 * way back this page has (2026-12-16). Another site, a download and the way
 * back itself carry nothing.
 */
(function () {
    'use strict';

    // This page with its own way back, so a second jump still leads back step by step
    // (navigation review, 2026-12-16: Discover, then Rival Tracker, then setup lost "Back to Discover").
    // A chain too long for an address starts again from this page.
    var LONGEST = 1500;
    function here() {
        var url = new URL(window.location.href);
        var full = url.pathname + url.search;
        if (full.length <= LONGEST) return full;
        url.searchParams.delete('back');
        return url.pathname + url.search;
    }

    // A store switch or an app picker shows the same page for another store or app: it is no
    // jump, so the page opened keeps the way back this page has (owner, 2026-12-16: switching
    // to Google Play on Rival Tracker lost "Back to Google Play").
    function keep(href) {
        var back = new URL(window.location.href).searchParams.get('back');
        if (!back || !href) return href;
        var url;
        try { url = new URL(href, window.location.href); } catch (err) { return href; }
        if (url.origin !== window.location.origin || url.searchParams.has('back')) return href;
        url.searchParams.set('back', back);
        return url.pathname + url.search + url.hash;
    }
    window.BackLink = { keep: keep };

    document.addEventListener('click', function (e) {
        var link = e.target.closest ? e.target.closest('a[href]') : null;
        if (link && link.closest('[data-keep-back]')) { link.setAttribute('href', keep(link.getAttribute('href'))); return; }
        if (!link || link.closest('nav') || link.hasAttribute('download') || link.hasAttribute('data-back-link')) return;
        var url;
        try { url = new URL(link.getAttribute('href'), window.location.href); } catch (err) { return; }
        if (url.origin !== window.location.origin) return;
        // The same page with another country, period or filter is the same place: it keeps
        // the way back this page has.
        if (url.pathname === window.location.pathname) { link.setAttribute('href', keep(link.getAttribute('href'))); return; }
        if (url.searchParams.has('back')) return;
        url.searchParams.set('back', here());
        link.setAttribute('href', url.pathname + url.search + url.hash);
    });
})();
