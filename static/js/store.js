/* The Store section's buttons and live progress (aso_pro/templates/aso_pro/store/).
 *
 * A button with data-store-post posts JSON to data-url:
 *   data-body         the JSON body (default {})
 *   data-keys         a selector: the values of the checked boxes go in body.keys
 *   data-locales      a selector: the values of the checked boxes go in body.locales
 *   data-text         a selector: that field's value goes in body.text
 *   data-needs-text   the button stays off while that field is blank (Post reply)
 *   data-feedback     a selector: that field's value goes in body.feedback
 *   data-page-form    Search pages' new page form: body.name and body.searches
 *                     (the picked suggestion's searches, or the typed ones)
 *   data-notes        every [data-note] text box's value goes in body.notes, by its
 *                     language (the Google Play store page's What's new)
 *   data-order        a selector: the data-shot-index of its [data-shot] children,
 *                     in the order they stand, go in body.order
 *   data-stay         reload where the page stands (a saved choice), not at its top
 *   data-confirm      a confirm dialog first, with this title, and:
 *     data-confirm-lines  its few short lines, split by "|": what it does,
 *                         how long, what happens if RespectASO stops
 *     data-confirm-ok     the button that goes ahead (default "Continue")
 *     data-confirm-alt    a second way to go ahead, posting data-confirm-alt-body
 *                         (JSON) merged into the body (Draft all: tonight)
 * then reloads the page in place (or opens the answer's url). An error is
 * shown in the closest [data-store-scope]'s [data-store-error], unless the
 * answer asks for a reload (a refused review reply: the page then offers Copy).
 *
 * Search pages: picking a suggested page fills the name with its own (unless
 * the person typed one); typing searches of one's own picks that choice; a
 * [data-shot-move] button ("-1" or "1") moves its screenshot one place in
 * its [data-shots] row.
 *
 * A button with data-copy-text copies that selector's field value
 * (static/js/clipboard.js, loaded first).
 *
 * An element with data-poll-url and data-poll-status is asked every few
 * seconds; its [data-poll-message] and [data-poll-bar] follow the run, and the
 * page reloads once the run's status changes.
 */
(function () {
    var tokenField = document.querySelector('[name=csrfmiddlewaretoken]');
    var csrf = tokenField ? tokenField.value : '';

    function checkedValues(selector) {
        return Array.prototype.map.call(document.querySelectorAll(selector + ':checked'), function (box) {
            return box.value;
        });
    }

    function showError(button, text) {
        var scope = button.closest('[data-store-scope]') || document;
        var box = scope.querySelector('[data-store-error]') || document.getElementById('store-error');
        if (!box) { window.alert(text); return; }
        if (box.hasAttribute('data-notice-live')) { window.Notice.show(box, text, 'error'); return; }
        box.textContent = text;
        box.classList.remove('hidden');
    }

    // A call App Store Connect or Google Play refused or failed (aso_pro/store/failure.py): the one
    // failure notice (aso_pro/store/_failure.html) in place of ``where``, with the setting that
    // fixes it, Try again when ``retry`` is given, and Copy details for the text to send us.
    function storeFailure(where, title, data, retry) {
        var template = document.getElementById('store-failure');
        if (!template || !where) { return false; }
        var notice = template.content.firstElementChild.cloneNode(true);
        notice.querySelector('[data-failure-title]').textContent = title;
        notice.querySelector('[data-failure-message]').textContent = data.error || 'Something went wrong.';
        var fix = notice.querySelector('[data-failure-fix]');
        if (data.fix_url) {
            fix.setAttribute('href', data.fix_url);
            fix.textContent = data.fix_label || 'Open Settings';
            fix.classList.remove('hidden');
        }
        var again = notice.querySelector('[data-failure-retry]');
        if (retry) {
            again.classList.remove('hidden');
            again.addEventListener('click', retry);
        }
        var copy = notice.querySelector('[data-failure-copy]');
        if (!data.report) { copy.remove(); }
        copy.addEventListener('click', function () {
            var shown = function () {
                var area = notice.querySelector('[data-failure-text]');
                area.value = data.report;
                area.classList.remove('hidden');
                area.focus();
                area.select();
                copy.textContent = 'Press Command-C to copy';
            };
            if (typeof window.copyTextToClipboard !== 'function') { shown(); return; }
            window.copyTextToClipboard(data.report).then(function () { copy.textContent = 'Copied'; }, shown);
        });
        if (where.hasAttribute('data-store-error')) {
            // A line kept for the page's own short messages stays, hidden, below the notice.
            where.classList.add('hidden');
            where.insertAdjacentElement('beforebegin', notice);
        } else {
            where.replaceWith(notice);
        }
        return true;
    }

    // A reload keeps the scroll position (the browser's own scroll restoration).
    function reloadInPlace() {
        window.location.reload();
    }

    // After the person acts (Apply, Create, Discard, Draft), the page opens at its top, where
    // the result is said, instead of where the button was: the place a reload restores is the
    // one it had when it left.
    function reloadAtTop() {
        window.scrollTo(0, 0);
        window.location.reload();
    }

    // The confirm dialog, built once: a title, a few short lines and its buttons.
    var confirmBox = null;
    function confirmDialog() {
        if (confirmBox) { return confirmBox; }
        confirmBox = document.createElement('dialog');
        confirmBox.id = 'store-confirm';
        confirmBox.setAttribute('aria-labelledby', 'store-confirm-title');
        confirmBox.className = 'w-full max-w-md rounded-xl border border-card-edge bg-card p-0 text-slate-200 backdrop:bg-black/60';
        confirmBox.innerHTML = '<div class="p-5">' +
            '<h2 class="card-title" id="store-confirm-title"></h2>' +
            '<ul class="mt-3 space-y-2 text-sm text-slate-300" data-confirm-lines></ul>' +
            '<div class="mt-5 flex flex-wrap justify-end gap-2">' +
            '<button type="button" class="btn-quiet" data-confirm-cancel>Cancel</button>' +
            '<button type="button" class="btn-secondary hidden" data-confirm-alt></button>' +
            '<button type="button" class="btn-primary" data-confirm-ok></button></div></div>';
        document.body.appendChild(confirmBox);
        confirmBox.querySelector('[data-confirm-cancel]').addEventListener('click', function () { confirmBox.close(); });
        return confirmBox;
    }

    function askFirst(button, go) {
        var box = confirmDialog();
        box.querySelector('#store-confirm-title').textContent = button.dataset.confirm;
        var list = box.querySelector('[data-confirm-lines]');
        list.innerHTML = '';
        (button.dataset.confirmLines || '').split('|').forEach(function (text) {
            text = text.trim();
            if (!text) { return; }
            var li = document.createElement('li');
            li.className = 'flex items-start gap-2';
            li.innerHTML = '<span class="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-purple-400" aria-hidden="true"></span>';
            var span = document.createElement('span');
            span.textContent = text;
            li.appendChild(span);
            list.appendChild(li);
        });
        var ok = box.querySelector('[data-confirm-ok]');
        var alt = box.querySelector('[data-confirm-alt]');
        ok.textContent = button.dataset.confirmOk || 'Continue';
        alt.textContent = button.dataset.confirmAlt || '';
        alt.classList.toggle('hidden', !button.dataset.confirmAlt);
        ok.onclick = function () { box.close(); go({}); };
        alt.onclick = function () {
            var extra = {};
            try { extra = JSON.parse(button.dataset.confirmAltBody || '{}'); } catch (e) { extra = {}; }
            box.close();
            go(extra);
        };
        box.showModal();
        ok.focus();
    }

    document.addEventListener('click', function (event) {
        var button = event.target.closest('[data-store-post]');
        if (!button) { return; }
        event.preventDefault();
        if (button.dataset.confirm) {
            askFirst(button, function (extra) { post(button, extra); });
            return;
        }
        post(button, {});
    });

    function post(button, extra) {
        var body = {};
        try { body = JSON.parse(button.dataset.body || '{}'); } catch (e) { body = {}; }
        Object.keys(extra || {}).forEach(function (key) { body[key] = extra[key]; });
        if (button.dataset.keys) { body.keys = checkedValues(button.dataset.keys); }
        if (button.dataset.locales) { body.locales = checkedValues(button.dataset.locales); }
        if (button.dataset.text) { body.text = (document.querySelector(button.dataset.text) || {}).value || ''; }
        if (button.dataset.feedback) {
            body.feedback = (document.querySelector(button.dataset.feedback) || {}).value || '';
        }
        if (button.hasAttribute('data-page-form')) { Object.assign(body, pageForm()); }
        if (button.hasAttribute('data-notes')) {
            body.notes = {};
            document.querySelectorAll('[data-note]').forEach(function (box) { body.notes[box.dataset.note] = box.value; });
        }
        if (button.dataset.order) {
            var row = document.querySelector(button.dataset.order);
            body.order = row ? Array.prototype.map.call(row.querySelectorAll('[data-shot]'), function (el) {
                return parseInt(el.dataset.shotIndex, 10);
            }) : [];
        }
        button.disabled = true;
        fetch(button.dataset.url, {
            method: 'POST',
            headers: {'X-CSRFToken': csrf, 'Content-Type': 'application/json'},
            body: JSON.stringify(body)
        }).then(function (response) {
            return response.json().then(function (data) { return {ok: response.ok, data: data}; });
        }).then(function (answer) {
            button.disabled = false;
            updateNeedsText();
            if (!answer.ok && answer.data.reload) { reloadInPlace(); return; }
            if (!answer.ok && answer.data.report) {
                // The notice goes where the person acted: their scope's error line, else right
                // under the button's row (inside an open dialog when the button is in one).
                var scope = button.closest('[data-store-scope]');
                var slot = scope ? scope.querySelector('[data-store-error]') : null;
                var row = button.parentElement;
                var old = (scope || row.parentElement).querySelector('[data-store-failure]');
                if (old) { old.remove(); }
                if (!slot) {
                    slot = document.createElement('div');
                    slot.className = 'mt-3';
                    row.insertAdjacentElement('afterend', slot);
                }
                if (storeFailure(slot, 'Could not finish this', answer.data, null)) {
                    var shownNotice = (scope || row.parentElement).querySelector('[data-store-failure]');
                    if (shownNotice) { shownNotice.scrollIntoView({block: 'nearest'}); }
                    return;
                }
            }
            if (!answer.ok) { showError(button, answer.data.error || 'Something went wrong. Try again.'); return; }
            if (answer.data.url) { window.location.href = answer.data.url; return; }
            if (button.hasAttribute('data-stay')) { reloadInPlace(); return; }
            reloadAtTop();
        }).catch(function () {
            button.disabled = false;
            updateNeedsText();
            showError(button, 'RespectASO did not answer. Try again.');
        });
    }

    // A button that sends a field's text stays off while the field is blank.
    function updateNeedsText() {
        document.querySelectorAll('[data-store-post][data-needs-text]').forEach(function (button) {
            var field = document.querySelector(button.dataset.text);
            button.disabled = !(field && field.value.trim());
        });
    }
    document.addEventListener('input', updateNeedsText);
    updateNeedsText();

    document.addEventListener('click', function (event) {
        var button = event.target.closest('[data-copy-text]');
        if (!button) { return; }
        event.preventDefault();
        var field = document.querySelector(button.dataset.copyText);
        copyTextToClipboard(field ? field.value : '').then(function () {
            // The plain label: the toast's green text does not read on a primary button.
            var label = button.dataset.copyLabel || button.textContent;
            button.dataset.copyLabel = label;
            button.textContent = 'Copied';
            clearTimeout(button._copiedTimer);
            button._copiedTimer = setTimeout(function () { button.textContent = label; }, 1500);
        }).catch(function () {
            showCopyToast(button, 'Copy failed', false);
        });
    });

    // Search pages' new page form.
    function pageForm() {
        var name = document.getElementById('store-page-name');
        var picked = document.querySelector("input[name='page-choice']:checked");
        var searches = [];
        if (picked && picked.value === 'idea') {
            searches = (picked.dataset.searches || '').split('|');
        } else {
            searches = ((document.getElementById('store-page-own') || {}).value || '').split(',');
        }
        return {
            name: name ? name.value.trim() : '',
            searches: searches.map(function (s) { return s.trim(); }).filter(Boolean)
        };
    }

    function fillName(text) {
        var name = document.getElementById('store-page-name');
        if (!name || (name.value && name.dataset.typed === '1')) { return; }
        name.value = text.slice(0, 30);
    }

    // Draft this page is the form's one main button: off, with the reason
    // beside it, until it has searches and a name.
    function updateDraft() {
        var button = document.getElementById('store-page-draft-button');
        var hint = document.getElementById('store-page-draft-hint');
        if (!button || !hint) { return; }
        var form = pageForm();
        var count = document.getElementById('store-page-name-count');
        var nameField = document.getElementById('store-page-name');
        if (count && nameField) { count.textContent = nameField.value.length + '/30'; }
        var reason = !form.searches.length ? 'searches' : (!form.name.trim() ? 'name' : 'ready');
        var problem = checkedProblem(form.searches);
        // What is left shows in its card above the button (aso/partials/left_to_do.html); the
        // line beside the button says only what comes next, or why typed searches cannot work.
        if (window.LeftToDo) {
            LeftToDo.mark('store-page-todo', 'searches', form.searches.length > 0);
            LeftToDo.mark('store-page-todo', 'name', !!form.name.trim());
        }
        button.disabled = reason !== 'ready' || problem !== '';
        hint.classList.toggle('text-amber-300', problem !== '');
        hint.classList.toggle('text-slate-400', problem === '');
        hint.classList.toggle('hidden', problem === '' && reason !== 'ready');
        hint.textContent = problem || (reason === 'ready' ? hint.dataset.hintReady : '');
    }

    // Typed searches are checked against the keyword field as they are typed (the server
    // reads them the way a draft does), so a search that cannot work is said before Draft.
    var checked = {key: '', problem: ''};
    var checkTimer = null;
    function checkedProblem(searches) {
        var own = document.getElementById('store-page-own-choice');
        var picked = document.querySelector("input[name='page-choice']:checked");
        var typing = !picked || picked.value === 'own' || !own;
        // The name rides along, so the session keeps the whole form as typed.
        var key = typing && searches.length ? searches.join(',') + '|' + ((document.getElementById('store-page-name') || {}).value || '') : '';
        if (!key) { return ''; }
        if (key === checked.key) { return checked.problem; }
        clearTimeout(checkTimer);
        checkTimer = setTimeout(function () {
            var button = document.getElementById('store-page-draft-button');
            if (!button || !button.dataset.checkUrl) { return; }
            fetch(button.dataset.checkUrl, {
                method: 'POST', credentials: 'same-origin',
                headers: {'X-CSRFToken': csrf, 'Content-Type': 'application/json'},
                body: JSON.stringify({app: parseInt(button.dataset.app, 10), searches: searches, own: true,
                                      name: (document.getElementById('store-page-name') || {}).value || ''})
            }).then(function (r) { return r.ok ? r.json() : null; }).then(function (data) {
                if (!data) { return; }
                checked = {key: key, problem: data.problem || ''};
                updateDraft();
            }).catch(function () {});
        }, 350);
        return '';
    }



    document.addEventListener('input', function (event) {
        if (event.target.id === 'store-page-name') {
            event.target.dataset.typed = event.target.value ? '1' : '';
            updateDraft();
        }
        if (event.target.id === 'store-page-own') {
            var own = document.getElementById('store-page-own-choice');
            if (own) { own.checked = true; }
            var first = event.target.value.split(',')[0].trim();
            fillName(first ? first.charAt(0).toUpperCase() + first.slice(1) : '');
            updateDraft();
        }
    });

    document.addEventListener('focusin', function (event) {
        if (event.target.id !== 'store-page-own') { return; }
        var own = document.getElementById('store-page-own-choice');
        if (own && !own.checked) {
            own.checked = true;
            var first = event.target.value.split(',')[0].trim();
            fillName(first ? first.charAt(0).toUpperCase() + first.slice(1) : '');
            updateDraft();
        }
    });

    document.addEventListener('change', function (event) {
        var choice = event.target.closest("input[name='page-choice']");
        if (!choice) { return; }
        if (choice.value === 'idea') { fillName(choice.dataset.name || ''); }
        if (choice.value === 'own') {
            var own = document.getElementById('store-page-own');
            if (own) {
                var first = own.value.split(',')[0].trim();
                fillName(first ? first.charAt(0).toUpperCase() + first.slice(1) : '');
                own.focus();
            }
        }
        updateDraft();
    });

    updateDraft();

    // A tab's explainer (aso/partials/store_intro.html): How it works beside the title opens it and
    // hides while it is open; its own Hide folds it back to the link.
    document.addEventListener('click', function (event) {
        var toggle = event.target.closest('[data-intro-toggle]');
        if (!toggle) { return; }
        var id = toggle.getAttribute('aria-controls');
        var card = document.getElementById(id);
        if (!card) { return; }
        var opening = card.classList.contains('hidden');
        card.classList.toggle('hidden', !opening);
        // Hide is kept, so the explainer stays folded on the next visit (aso.store_preview.intro_open).
        if (toggle.dataset.introHide && window.Notice) { window.Notice.dismiss([toggle.dataset.introHide]); }
        document.querySelectorAll('[data-intro-toggle][aria-controls="' + id + '"]').forEach(function (el) {
            el.setAttribute('aria-expanded', opening ? 'true' : 'false');
            if (el.hasAttribute('data-intro-link')) { el.classList.toggle('hidden', opening); }
        });
        var next = opening ? card.querySelector('[data-intro-toggle]') : document.getElementById(id + '-link');
        if (next) { next.focus(); }
    });

    // A search page's screenshots: move one a place left or right.
    document.addEventListener('click', function (event) {
        var button = event.target.closest('[data-shot-move]');
        if (!button) { return; }
        var shot = button.closest('[data-shot]');
        var step = parseInt(button.dataset.shotMove, 10);
        var other = step < 0 ? shot.previousElementSibling : shot.nextElementSibling;
        if (!other) { return; }
        if (step < 0) { shot.parentNode.insertBefore(shot, other); } else { shot.parentNode.insertBefore(other, shot); }
        var row = shot.parentNode;
        var order = [];
        row.querySelectorAll('[data-shot]').forEach(function (el, i) {
            var number = el.querySelector('[data-shot-number]');
            if (number) { number.textContent = String(i + 1); }
            var left = el.querySelector('[data-shot-move="-1"]');
            var right = el.querySelector('[data-shot-move="1"]');
            left.disabled = i === 0;
            right.disabled = !el.nextElementSibling;
            left.setAttribute('aria-label', 'Move screenshot ' + (i + 1) + ' left');
            right.setAttribute('aria-label', 'Move screenshot ' + (i + 1) + ' right');
            order.push(parseInt(el.dataset.shotIndex, 10));
        });
        button.focus();
        // Saved at once, so a reload or Back keeps the person's order.
        if (row.dataset.saveUrl) {
            fetch(row.dataset.saveUrl, {
                method: 'POST', credentials: 'same-origin',
                headers: {'X-CSRFToken': csrf, 'Content-Type': 'application/json'},
                body: JSON.stringify({order: order}),
            }).then(function (r) { return r.ok ? r.json() : null; }).then(function (data) {
                var note = row.parentNode.querySelector('[data-order-note]');
                if (data && data.note && note) { note.textContent = data.note; }
            }).catch(function () {});
        }
    });

    // A checkbox list's "Apply" stays off while nothing is checked, and its line, its dialog and
    // its steps to live say what the ticked fields do: promotional text alone goes live at once,
    // anything else goes into the version the person submits (screens.going_live_variants).
    function syncApply(button) {
        var keys = checkedValues(button.dataset.keys || button.dataset.locales);
        var none = keys.length === 0;
        button.disabled = none;
        var promo = keys.filter(function (key) { return /:promotional_text$/.test(key); }).length;
        var kind = promo === keys.length ? 'Promo' : (promo ? 'Mixed' : 'Rest');
        if (!none && button.dataset['lines' + kind]) { button.dataset.confirmLines = button.dataset['lines' + kind]; }
        // Off, the button says why beside it.
        var hint = button.dataset.noneHint ? document.querySelector(button.dataset.noneHint) : null;
        if (hint) { hint.textContent = none ? hint.dataset.hintNone : (hint.dataset['hint' + kind] || hint.dataset.hintSome); }
        document.querySelectorAll('[data-review-path="' + button.id + '"]').forEach(function (path) {
            path.hidden = none || kind === 'Promo';
        });
    }
    document.addEventListener('change', function (event) {
        var box = event.target.closest('[data-keys-for]');
        var button = box ? document.getElementById(box.dataset.keysFor) : null;
        if (button) { syncApply(button); }
    });
    document.querySelectorAll('[data-lines-promo]').forEach(syncApply);

    // The language picker of both stores (aso_pro/store/_language_picker.html): search, Select all
    // and Clear on the rows in view, the count, and "Not saved yet" from the first change.
    function lpSync(picker, changed) {
        var n = picker.querySelectorAll('input[type=checkbox]:checked').length;
        var count = picker.querySelector('[data-lp-count]');
        if (count) { count.textContent = n ? n + (n === 1 ? ' language picked' : ' languages picked') : 'No language picked'; }
        if (changed) {
            var unsaved = picker.querySelector('[data-lp-unsaved]');
            if (unsaved) { unsaved.classList.remove('hidden'); }
        }
    }
    document.querySelectorAll('[data-lp]').forEach(function (picker) { lpSync(picker, false); });
    document.addEventListener('change', function (event) {
        var picker = event.target.closest('[data-lp]');
        if (picker && event.target.type === 'checkbox') { lpSync(picker, true); }
    });
    document.addEventListener('input', function (event) {
        if (!event.target.matches('[data-lp-search]')) { return; }
        var picker = event.target.closest('[data-lp]');
        var words = event.target.value.trim().toLowerCase();
        var shown = 0;
        picker.querySelectorAll('[data-lp-section]').forEach(function (section) {
            var inSection = 0;
            section.querySelectorAll('[data-lp-row]').forEach(function (row) {
                var match = !words || row.dataset.name.indexOf(words) !== -1;
                row.hidden = !match;
                if (match) { inSection += 1; }
            });
            section.hidden = inSection === 0;
            shown += inSection;
        });
        // While searching, the matches stand as one list under their section's title.
        picker.querySelectorAll('[data-lp-group-title]').forEach(function (title) { title.hidden = !!words; });
        var nothing = picker.querySelector('[data-lp-nothing]');
        if (nothing) { nothing.classList.toggle('hidden', shown > 0); }
    });
    document.addEventListener('click', function (event) {
        var all = event.target.closest('[data-lp-all]');
        var none = event.target.closest('[data-lp-none]');
        if (!all && !none) { return; }
        var section = (all || none).closest('[data-lp-section]');
        section.querySelectorAll('[data-lp-row]').forEach(function (row) {
            if (!row.hidden) { row.querySelector('input[type=checkbox]').checked = !!all; }
        });
        lpSync(section.closest('[data-lp]'), true);
    });

    // Dialogs opened from a tile: data-dialog-open="<id>", closed by data-dialog-close or Escape.
    // A link to #store-languages (a finding's "Add German") opens the languages dialog.
    document.addEventListener('click', function (event) {
        var opener = event.target.closest('[data-dialog-open]');
        if (opener) {
            var dialog = document.getElementById(opener.dataset.dialogOpen);
            if (dialog && dialog.showModal) { dialog.showModal(); }
            return;
        }
        var closer = event.target.closest('[data-dialog-close]');
        if (closer) { closer.closest('dialog').close(); }
    });
    if (window.location.hash === '#store-languages') {
        var languages = document.getElementById('store-languages-dialog');
        if (languages && languages.showModal) { languages.showModal(); }
    }

    // The Custom product pages tab asks Apple for its pages as it opens and shows them again
    // only when something changed there (submitted, approved, rejected or deleted).
    document.querySelectorAll('[data-pages-refresh]').forEach(function (box) {
        fetch(box.dataset.pagesRefresh, {
            method: 'POST', credentials: 'same-origin',
            headers: {'X-CSRFToken': csrf, 'Content-Type': 'application/json'},
            body: box.dataset.body || '{}'
        }).then(function (r) { return r.ok ? r.json() : null; }).then(function (data) {
            if (data && data.changed) { reloadInPlace(); }
        }).catch(function () { /* the stored list stays */ });
    });

    // A part that has never been read from Apple (data-store-autoread) is read
    // once the page shows, so opening the tab never waits for Apple.
    document.querySelectorAll('[data-store-autoread]').forEach(function (box) {
        // A long first read says how far it is (data-progress-line answers {"line"}).
        var line = box.querySelector('[data-reading-line]');
        var ticking = box.dataset.progressLine && line ? setInterval(function () {
            fetch(box.dataset.progressLine, {credentials: 'same-origin'})
                .then(function (r) { return r.ok ? r.json() : null; })
                .then(function (data) { if (data && data.line && line.isConnected) { line.textContent = data.line; } })
                .catch(function () { /* the last line stays */ });
        }, 1500) : null;
        fetch(box.dataset.url, {
            method: 'POST',
            headers: {'X-CSRFToken': csrf, 'Content-Type': 'application/json'},
            body: box.dataset.body || '{}'
        }).then(function (response) {
            return response.json().then(function (data) { return {ok: response.ok, data: data}; });
        }).then(function (answer) {
            if (ticking) { clearInterval(ticking); }
            if (answer.ok) { reloadInPlace(); return; }
            if (answer.data.report) {
                var where = box.closest('.card-running, .job-row-running') || box;
                // Two reads the same refusal stopped (the page and the app check) show one notice.
                var shown = Array.prototype.some.call(document.querySelectorAll('[data-failure-message]'), function (m) {
                    return m.textContent === answer.data.error;
                });
                if (shown) { where.remove(); return; }
                if (storeFailure(where, box.dataset.failedTitle || 'Could not read your store page', answer.data,
                        reloadInPlace)) { return; }
            }
            readFailed(box, answer.data.error || 'Apple did not answer. Try again in a minute.');
        }).catch(function () {
            if (ticking) { clearInterval(ticking); }
            readFailed(box, 'RespectASO did not answer. Try again.');
        });
    });

    // A read that failed stops spinning, says so in its title, and offers to try again.
    function readFailed(box, message) {
        var spinner = box.querySelector('.animate-spin');
        if (spinner) { spinner.remove(); }
        // Nothing is working any more: back to the plain ground.
        var ground = box.closest('.card-running, .job-row-running');
        if (ground) { ground.classList.remove('card-running', 'job-row-running'); }
        var title = box.querySelector('.card-title');
        if (title) { title.textContent = box.dataset.failedTitle || 'Could not read your store page'; }
        var lead = box.querySelector('.card-lead');
        if (lead) { lead.remove(); }
        var error = box.querySelector('[data-store-error]');
        if (!error) { showError(box, message); return; }
        error.textContent = message;
        error.classList.remove('hidden');
        if (!box.querySelector('[data-store-retry]')) {
            var retry = document.createElement('button');
            retry.type = 'button';
            retry.className = 'btn-secondary ml-auto shrink-0 py-1.5 text-xs';
            retry.dataset.storeRetry = '';
            retry.textContent = 'Try again';
            retry.addEventListener('click', reloadInPlace);
            error.insertAdjacentElement('afterend', retry);
        }
    }

    // The app switcher beside the title opens this tab for the chosen app.
    // Until the page arrives, the button spins and the page under the
    // header fades, so a switch answers at once (owner, 2026-11-14: a
    // switch that showed nothing read as broken). The Store templates load
    // this file in the scripts block, after country-picker.js: loaded
    // before it, the switcher was never wired and choosing an app did nothing.
    if (window.CountryPicker && CountryPicker.get('store-app-switch')) {
        var shown = (CountryPicker.get('store-app-switch').getSelected() || [])[0];
        CountryPicker.onChange('store-app-switch', function (values) {
            if (!values[0]) { return; }
            var picker = document.getElementById('store-app-switch');
            if (values[0] === '#add-app') {
                // "Add an app…": the Add an app dialog (static/js/add-app.js), and the picker
                // goes back to the app on screen.
                var instance = CountryPicker.get('store-app-switch');
                instance.selected = shown ? [shown] : [];
                instance.updateButton();
                if (window.AddApp) { window.AddApp.open(picker.querySelector('button') || picker); }
                return;
            }
            var page = picker.closest('[data-store-tab]');
            if (page) {
                page.setAttribute('aria-busy', 'true');
                Array.prototype.forEach.call(page.children, function (part) {
                    if (part.tagName === 'NAV' || part.contains(picker)) { return; }
                    part.classList.add('opacity-50', 'pointer-events-none', 'transition-opacity', 'store-opening');
                });
            }
            var label = picker.querySelector('.cp-button-text');
            if (label && !picker.querySelector('.store-spinner')) {
                label.insertAdjacentHTML('beforebegin', '<span class="store-spinner animate-spin h-3.5 w-3.5 border-2 border-purple-400 border-t-transparent rounded-full shrink-0" aria-hidden="true"></span>');
            }
            window.location.href = window.BackLink ? window.BackLink.keep(values[0]) : values[0];
        });
        // Back to this page from the browser's cache: undo the fade.
        window.addEventListener('pageshow', function (event) {
            if (!event.persisted) { return; }
            document.querySelectorAll('.store-opening').forEach(function (part) {
                part.classList.remove('opacity-50', 'pointer-events-none', 'store-opening');
            });
            document.querySelectorAll('.store-spinner').forEach(function (spin) { spin.remove(); });
            var busy = document.querySelector('[data-store-tab][aria-busy]');
            if (busy) { busy.removeAttribute('aria-busy'); }
        });
    }

    // Every text box a person writes in shows its whole text and counts it against its limit
    // (data-grow, a [data-count-for] beside it); one place for every Store screen.
    function grow(box) {
        box.style.height = 'auto';
        box.style.height = box.scrollHeight + 2 + 'px';
        var count = document.querySelector('[data-count-for="' + box.id + '"]');
        if (count) {
            var limit = parseInt(box.dataset.countLimit, 10) || 0;
            count.textContent = box.value.length + '/' + limit;
            count.classList.toggle('text-amber-200', limit && box.value.length > limit);
            count.classList.toggle('text-slate-400', !(limit && box.value.length > limit));
        }
    }
    document.querySelectorAll('textarea[data-grow]').forEach(grow);
    document.addEventListener('input', function (event) {
        if (event.target.matches && event.target.matches('textarea[data-grow]')) { grow(event.target); }
    });
    window.addEventListener('resize', function () { document.querySelectorAll('textarea[data-grow]').forEach(grow); });
    // A box inside a part that was closed is fitted again when it opens.
    document.addEventListener('toggle', function (event) {
        if (event.target.open) { event.target.querySelectorAll('textarea[data-grow]').forEach(grow); }
    }, true);

    var watched = document.querySelectorAll('[data-poll-url]');
    if (!watched.length) { return; }
    function poll() {
        Array.prototype.forEach.call(watched, function (el) {
            fetch(el.dataset.pollUrl, {headers: {'Accept': 'application/json'}})
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.status !== el.dataset.pollStatus) { reloadInPlace(); return; }
                    // A step that finished shows its result at once.
                    var changed = (data.steps || []).some(function (step) {
                        var box = el.querySelector('[data-step="' + step.key + '"]');
                        return box && box.dataset.stepState !== step.state;
                    });
                    if (changed) { reloadInPlace(); return; }
                    var message = el.querySelector('[data-poll-message]');
                    // A draft waiting for the night keeps saying when it starts.
                    if (message && data.progress_message && !data.tonight) { message.textContent = data.progress_message; }
                    var bar = el.querySelector('[data-poll-bar]');
                    if (bar) { bar.style.width = (data.progress_percent || 0) + '%'; }
                })
                .catch(function () { /* the next tick tries again */ });
        });
    }
    setInterval(poll, 3000);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) { poll(); } });
})();
