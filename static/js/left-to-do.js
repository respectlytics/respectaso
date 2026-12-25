/* What is left before a screen's main action (aso/partials/left_to_do.html, aso/left_to_do.py).
 *
 * LeftToDo.mark(list, key, done) ticks one item off (or back on): the title's count, which
 * button leads, the card itself (hidden once nothing is left) and the buttons the card holds
 * off (its data-gate selector) all follow. A line marked data-left-waiting="<card id>" shows
 * only while something is left. An item's button opens a dialog (data-left-dialog), clicks
 * another control (data-left-click) or puts the cursor in a field (data-left-focus).
 * The brand question (static/js/brand-rules.js) ticks an item keyed "brand" by itself, and an
 * item with data-left-field (a selector) is done while that field holds something; a script
 * that fills such a field calls LeftToDo.check().
 */
(function () {
    'use strict';

    function plural(noun, count) {
        if (count === 1) { return noun; }
        return /[^aeiou]y$/.test(noun) ? noun.slice(0, -1) + 'ies' : noun + 's';
    }

    function find(list) { return typeof list === 'string' ? document.getElementById(list) : list; }

    function left(list) {
        list = find(list);
        return list ? list.querySelectorAll('[data-left-item]:not(.is-done)').length : 0;
    }

    function refresh(list) {
        list = find(list);
        if (!list) { return; }
        var count = left(list);
        list.querySelector('[data-left-title]').textContent =
            'Before you ' + list.dataset.action + ': ' + count + ' ' + plural(list.dataset.noun || 'step', count) + ' left';
        var first = list.querySelector('[data-left-item]:not(.is-done)');
        list.querySelectorAll('[data-left-item]').forEach(function (row) {
            var lead = row === first;
            row.querySelectorAll('[data-left-act]').forEach(function (act) {
                act.classList.toggle('btn-primary', lead);
                act.classList.toggle('btn-secondary', !lead);
            });
            // A numbered step on the screen (data-left-mark="<key>") turns into a check once done.
            document.querySelectorAll('[data-left-mark="' + row.dataset.leftItem + '"]').forEach(function (step) {
                step.classList.toggle('is-done', row.classList.contains('is-done'));
            });
            var state = row.querySelector('[data-left-state]');
            if (state) { state.textContent = row.classList.contains('is-done') ? ', done' : ', still to do'; }
        });
        list.classList.toggle('hidden', count === 0);
        if (list.dataset.gate) {
            document.querySelectorAll(list.dataset.gate).forEach(function (button) {
                if (count) { button.disabled = true; button.dataset.leftHeld = '1'; }
                else if (button.dataset.leftHeld) { button.disabled = false; delete button.dataset.leftHeld; }
            });
        }
        document.querySelectorAll('[data-left-waiting="' + list.id + '"]').forEach(function (line) {
            line.classList.toggle('hidden', count === 0);
        });
    }

    function mark(list, key, done) {
        list = find(list);
        if (!list) { return; }
        var row = list.querySelector('[data-left-item="' + key + '"]');
        if (!row) { return; }
        row.classList.toggle('is-done', !!done);
        refresh(list);
    }

    document.addEventListener('click', function (event) {
        var act = event.target.closest('[data-left-to-do] [data-left-dialog], [data-left-to-do] [data-left-click], [data-left-to-do] [data-left-focus]');
        if (!act) { return; }
        if (act.dataset.leftDialog) {
            var dialog = document.getElementById(act.dataset.leftDialog);
            if (dialog && !dialog.open) { dialog.showModal(); }
        } else if (act.dataset.leftClick) {
            var target = document.querySelector(act.dataset.leftClick);
            if (target) { target.click(); }
        } else if (act.dataset.leftFocus) {
            var field = document.querySelector(act.dataset.leftFocus);
            if (field) {
                field.scrollIntoView({block: 'center', behavior: 'smooth'});
                field.focus();
            }
        }
    });

    document.addEventListener('brand-rules:change', function (event) {
        document.querySelectorAll('[data-left-to-do]').forEach(function (list) {
            mark(list, 'brand', event.detail && event.detail.answered);
        });
    });

    // Items that follow a field: done while it holds something.
    function check() {
        document.querySelectorAll('[data-left-to-do]').forEach(function (list) {
            var rows = list.querySelectorAll('[data-left-field]');
            if (!rows.length) { return; }
            rows.forEach(function (row) {
                var field = document.querySelector(row.dataset.leftField);
                row.classList.toggle('is-done', !!(field && (field.value || '').trim()));
            });
            refresh(list);
        });
    }
    document.addEventListener('input', check);
    document.addEventListener('change', check);

    function init() {
        document.querySelectorAll('[data-left-to-do]').forEach(refresh);
        check();
    }
    if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }

    window.LeftToDo = {mark: mark, refresh: refresh, left: left, check: check};
})();
