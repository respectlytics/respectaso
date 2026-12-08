/* The brand question (aso_pro/_includes/brand_row.html, aso_pro/text_rules.py).
 *
 * Change… opens the dialog; Save stores the answer for the app (the row's
 * data-url) and updates the row and its hidden inputs, which a run's form
 * sends as brand and brand_position. A page whose app can change calls
 * BrandRules.load(row, appId) to show that app's answer. Every change fires
 * "brand-rules:change" on the row, with detail {answered}.
 */
(function () {
    'use strict';

    function csrf() { return (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || ''; }
    function q(row, sel) { return row.querySelector(sel); }
    function words(text) {
        return (text || '').split(',').map(function (w) { return w.trim().toLowerCase(); })
            .filter(function (w, i, all) { return w && all.indexOf(w) === i; });
    }

    function previews(row) {
        var box = q(row, '[data-sample]');
        var brand = q(row, '[data-brand-name]').value.trim() || 'Brand';
        var sample = box.dataset.sample || "Your app's name";
        var colon = box.dataset.colon || ': ';
        var text = {end: sample + colon + brand, front: brand + colon + sample, none: sample};
        row.querySelectorAll('[data-brand-preview]').forEach(function (el) {
            el.textContent = text[el.dataset.brandPreview] || '';
        });
        var chosen = q(row, '[data-brand-choice]:checked');
        q(row, '[data-brand-save]').disabled = !chosen;
    }

    function show(row, data) {
        row.dataset.answered = data.answered ? '1' : '';
        if (data.app_id !== undefined) {
            row.dataset.url = row.dataset.urlPattern.replace('/0/', '/' + data.app_id + '/');
        }
        q(row, '[data-brand-input]').value = data.answered ? (data.brand || '') : '';
        q(row, '[data-brand-position-input]').value = data.answered ? (data.position || '') : '';
        var summary = q(row, '[data-brand-summary]');
        summary.textContent = '';
        if (!data.answered) {
            var span = document.createElement('span');
            span.className = 'text-amber-200';
            span.textContent = 'Not chosen yet';
            summary.appendChild(span);
        } else {
            summary.textContent = data.position === 'none' ? 'Left out'
                : data.brand + (data.position === 'front' ? ', at the front' : ', at the end');
        }
        q(row, '[data-brand-open]').textContent = data.answered ? 'Change…' : 'Choose…';
        q(row, '[data-brand-name]').value = data.brand || '';
        row.querySelectorAll('[data-brand-choice]').forEach(function (el) {
            el.checked = el.value === data.position;
        });
        q(row, '[data-brand-avoid]').value = (data.avoid || []).join(', ');
        if (data.sample !== undefined) {
            q(row, '[data-sample]').dataset.sample = data.sample;
            q(row, '[data-sample]').dataset.colon = data.colon || ': ';
        }
        var left = (data.avoid || []).concat(data.removed || []);
        q(row, '[data-brand-avoid-list]').textContent = left.join(', ');
        q(row, '[data-brand-avoid-line]').classList.toggle('hidden', !left.length);
        previews(row);
        // A button that starts a draft waits for the answer, and the line under it says so.
        document.querySelectorAll('[data-needs-brand]').forEach(function (el) { el.disabled = !data.answered; });
        document.querySelectorAll('[data-brand-needed]').forEach(function (el) {
            el.classList.toggle('hidden', !!data.answered);
        });
        row.dispatchEvent(new CustomEvent('brand-rules:change', {bubbles: true, detail: {answered: !!data.answered}}));
    }

    function load(row, appId) {
        if (!appId) { return; }
        row.dataset.url = row.dataset.urlPattern.replace('/0/', '/' + appId + '/');
        fetch(row.dataset.url, {headers: {'Accept': 'application/json'}})
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) { if (data) { show(row, data); } })
            .catch(function () { /* the row keeps what it shows */ });
    }

    function save(row) {
        var chosen = q(row, '[data-brand-choice]:checked');
        var error = q(row, '[data-brand-error]');
        error.classList.add('hidden');
        var body = {brand: q(row, '[data-brand-name]').value.trim(), position: chosen ? chosen.value : '',
                    avoid: words(q(row, '[data-brand-avoid]').value)};
        var button = q(row, '[data-brand-save]');
        button.disabled = true;
        fetch(row.dataset.url, {method: 'POST', headers: {'X-CSRFToken': csrf(), 'Content-Type': 'application/json'},
                                body: JSON.stringify(body)})
            .then(function (r) { return r.json().then(function (data) { return {ok: r.ok, data: data}; }); })
            .then(function (res) {
                if (!res.ok) { throw new Error(res.data.error || 'Not saved. Try again.'); }
                show(row, res.data);
                q(row, '[data-brand-dialog]').close();
            })
            .catch(function (e) {
                error.textContent = e.message || 'Not saved. Try again.';
                error.classList.remove('hidden');
                button.disabled = false;
            });
    }

    function wire(row) {
        var dialog = q(row, '[data-brand-dialog]');
        q(row, '[data-brand-open]').addEventListener('click', function () {
            previews(row);
            dialog.showModal();
            q(row, '[data-brand-name]').focus();
        });
        row.querySelectorAll('[data-brand-close]').forEach(function (el) {
            el.addEventListener('click', function () { dialog.close(); });
        });
        q(row, '[data-brand-name]').addEventListener('input', function () { previews(row); });
        row.querySelectorAll('[data-brand-choice]').forEach(function (el) {
            el.addEventListener('change', function () { previews(row); });
        });
        q(row, '[data-brand-save]').addEventListener('click', function () { save(row); });
        // Enter saves the answer and never reaches the run's form around the row.
        q(row, '[data-brand-form]').addEventListener('keydown', function (event) {
            if (event.key === 'Enter' && event.target.tagName !== 'TEXTAREA' && event.target.tagName !== 'BUTTON') {
                event.preventDefault();
                if (!q(row, '[data-brand-save]').disabled) { save(row); }
            }
        });
        previews(row);
        if (row.dataset.follow) { follow(row); }
    }

    // On a run's form: the row shows the picked app's answer, and only while an app of the
    // person's is picked ("My app" on the Researcher and Competitor forms). Hidden, it sends no brand.
    function follow(row) {
        var select = document.querySelector(row.dataset.follow);
        function update() {
            var mode = document.querySelector('input[name="score_for"]:checked');
            var mine = !row.dataset.followMode || (mode && mode.value === 'mine');
            var id = select ? select.value : '';
            var on = !!(mine && id);
            row.classList.toggle('hidden', !on);
            q(row, '[data-brand-input]').disabled = !on;
            q(row, '[data-brand-position-input]').disabled = !on;
            if (on && row.dataset.appId !== id) {
                row.dataset.appId = id;
                load(row, id);
            }
        }
        if (select) { select.addEventListener('change', update); }
        document.querySelectorAll('input[name="score_for"]').forEach(function (el) {
            el.addEventListener('change', update);
        });
        update();
    }

    document.querySelectorAll('[data-brand-rules]').forEach(wire);
    window.BrandRules = {load: load, answered: function (row) { return row.dataset.answered === '1'; }};
})();
