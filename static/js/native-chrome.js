/**
 * NativeChrome - in the Mac app, hands the native toolbar, the menu bar and
 * the Dock what this page shows (aso/desktop_bridge.py, chrome); the Mac app
 * draws them (desktop/native_chrome.py).
 *
 * Loaded only where the native toolbar is on screen (base.html, native_chrome).
 * It mirrors, never replaces: the To do count stays [data-todo-count] (kept
 * current by static/js/todo-badge.js) and Activity stays #activity-pill and
 * its panel (static/js/activity-indicator.js); this file reports what they
 * show and opens the panel when the toolbar's Activity button is clicked.
 */
(function () {
    'use strict';

    var node = document.getElementById('native-chrome-data');
    var data = node ? JSON.parse(node.textContent || '{}') : {};

    function api() { return window.pywebview && window.pywebview.api; }

    function ready(fn) {
        if (api() && api().chrome_page) { fn(); return; }
        window.addEventListener('pywebviewready', fn, {once: true});
    }

    // The To do count, for the Dock badge.
    function badge() {
        var el = document.querySelector('[data-todo-count]');
        var n = el ? parseInt(el.textContent, 10) || 0 : 0;
        api().chrome_badge(el && el.classList.contains('hidden') && !n ? 0 : n);
    }

    // What the Activity pill shows, for the toolbar's Activity button.
    var lastActivity = '';
    function activity() {
        var pill = document.getElementById('activity-pill');
        if (!pill) return;
        function shown(id) {
            var el = document.getElementById(id);
            return !!el && !el.classList.contains('hidden');
        }
        var visible = !pill.classList.contains('hidden') && !pill.classList.contains('opacity-0');
        var state = {
            visible: visible,
            label: (pill.getAttribute('aria-label') || '').trim(),
            icon: shown('activity-spinner') ? 'running' : shown('activity-done') ? 'done'
                : shown('activity-failed') ? 'failed' : 'waiting'
        };
        var key = JSON.stringify(state);
        if (key === lastActivity) return;
        lastActivity = key;
        api().chrome_activity(state);
    }

    function watch() {
        var count = document.querySelector('[data-todo-count]');
        if (count) new MutationObserver(badge).observe(count, {childList: true, characterData: true, subtree: true, attributes: true});
        var pill = document.getElementById('activity-pill');
        if (pill) new MutationObserver(activity).observe(pill, {attributes: true, childList: true, characterData: true, subtree: true});
    }

    window.NativeChrome = {
        // The toolbar's Activity button.
        toggleActivity: function () {
            var panel = document.getElementById('activity-panel');
            if (!panel || !window.ActivityIndicator) return;
            if (panel.classList.contains('hidden')) window.ActivityIndicator.open();
            else window.ActivityIndicator.close();
        }
    };

    ready(function () {
        api().chrome_page(data, location.origin);
        badge();
        activity();
        watch();
    });
})();
