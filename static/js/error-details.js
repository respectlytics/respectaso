/* The one panel for an unexpected error (aso/partials/error_details.html).
 *
 * When any request of the page is answered 500 or more with RespectASO's
 * error JSON (aso/error_views.py server_error: "reference" and "report"),
 * the panel shows the reference, a Copy details button for the report and,
 * in the Mac app, Show log file. The page's own message still shows the
 * answer's "error", which holds the same reference.
 *
 * It wraps window.fetch once and only looks: the page gets the original
 * promise and response, only a clone() of an error answer is read, and
 * nothing it does can throw into the page. A reference the person closed
 * is not shown again on this page (pages that poll would bring it back).
 *
 * Loaded in the head of both editions' base.html, before any page script
 * fetches. Copying goes through copyTextToClipboard (static/js/clipboard.js).
 */
(function () {
    'use strict';
    if (window.__respectasoErrorDetails || typeof window.fetch !== 'function') { return; }
    window.__respectasoErrorDetails = true;

    var originalFetch = window.fetch;
    var closed = {};
    var current = null;

    function panel() { return document.getElementById('error-details'); }

    function bridge() { return window.pywebview && window.pywebview.api; }

    // An open modal dialog sits in the top layer, above everything on <body>: the panel
    // goes inside it to stay on top and clickable, and back to <body> otherwise
    // (static/js/tooltip.js host() does the same for a tip).
    function host(box) {
        var modal = null;
        try { modal = document.querySelector('dialog:modal'); } catch (e) {
            modal = document.querySelector('dialog[open]');
        }
        var parent = modal || document.body;
        if (parent && box.parentNode !== parent) { parent.appendChild(box); }
    }

    function show(data) {
        var box = panel();
        if (!box || closed[data.reference]) { return; }
        current = data;
        host(box);
        box.querySelector('[data-error-reference]').textContent = data.reference;
        var copy = box.querySelector('[data-error-copy]');
        copy.textContent = 'Copy details';
        box.querySelector('[data-error-text]').classList.add('hidden');
        var log = box.querySelector('[data-error-log]');
        var api = bridge();
        log.classList.toggle('hidden', !(api && api.show_log));
        box.classList.remove('hidden');
    }

    function look(response) {
        try {
            if (!response || response.status < 500) { return; }
            var type = (response.headers && response.headers.get('Content-Type')) || '';
            if (type.indexOf('json') < 0) { return; }
            response.clone().json().then(function (data) {
                if (data && typeof data === 'object' && typeof data.reference === 'string' && data.reference
                        && typeof data.report === 'string' && data.report) {
                    show(data);
                }
            }, function () { /* not RespectASO's error JSON */ });
        } catch (e) { /* the page's own handling is never disturbed */ }
    }

    window.fetch = function () {
        var promise = originalFetch.apply(window, arguments);
        promise.then(look, function () { /* the page handles its own network errors */ });
        return promise;
    };

    document.addEventListener('click', function (event) {
        var box = panel();
        if (!box || !current || !box.contains(event.target)) { return; }
        var copy = event.target.closest('[data-error-copy]');
        if (copy && typeof window.copyTextToClipboard === 'function') {
            window.copyTextToClipboard(current.report).then(function () {
                copy.textContent = 'Copied';
            }, function () {
                // No clipboard here: the details show selected, ready for Command-C.
                var area = box.querySelector('[data-error-text]');
                area.value = current.report;
                area.classList.remove('hidden');
                area.focus();
                area.select();
                copy.textContent = 'Press Command-C to copy';
            });
            return;
        }
        if (event.target.closest('[data-error-log]')) {
            var api = bridge();
            if (api && api.show_log) { api.show_log(); }
            return;
        }
        if (event.target.closest('[data-notice-close]')) {
            closed[current.reference] = true;
            current = null;
        }
    });
})();
