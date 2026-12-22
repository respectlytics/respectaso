/* The store page screen, loaded after store.js: choosing images, typed text kept
 * across a reload, and a picture that cannot load. */
(function () {
    var tokenField = document.querySelector('[name=csrfmiddlewaretoken]');
    var csrf = tokenField ? tokenField.value : '';
    var keepTyped = function () { return Promise.resolve(); };

    function say(scope, text) {
        var box = scope.querySelector('[data-store-error]');
        if (!box) { return; }
        box.textContent = text;
        box.classList.remove('hidden');
    }

    document.addEventListener('click', function (event) {
        var button = event.target.closest('[data-choose]');
        if (!button) { return; }
        var field = document.getElementById(button.dataset.choose);
        if (field) { field.click(); }
    });

    document.addEventListener('change', function (event) {
        var field = event.target.closest('input[type=file][data-stage-url]');
        if (!field || !field.files.length) { return; }
        var scope = field.closest('[data-store-scope]') || document;
        var max = parseInt(field.dataset.maxBytes, 10) || 0;
        var big = Array.prototype.filter.call(field.files, function (f) { return max && f.size > max; });
        if (big.length) { say(scope, big[0].name + ' is too large to be a store image.'); field.value = ''; return; }
        var form = new FormData();
        form.append('app', field.dataset.app);
        form.append('kind', field.dataset.kind);
        form.append('language', field.dataset.language);
        Array.prototype.forEach.call(field.files, function (f) { form.append('images', f, f.name); });
        var button = scope.querySelector('[data-choose]');
        if (button) { button.disabled = true; }
        keepTyped().then(function () {
            return fetch(field.dataset.stageUrl, {method: 'POST', headers: {'X-CSRFToken': csrf}, body: form});
        })
            .then(function (r) { return r.json().then(function (data) { return {ok: r.ok, data: data}; }); })
            .then(function (answer) {
                if (button) { button.disabled = false; }
                field.value = '';
                if (!answer.ok) { say(scope, answer.data.error || 'Something went wrong. Try again.'); return; }
                window.location.reload();
            })
            .catch(function () {
                if (button) { button.disabled = false; }
                field.value = '';
                say(scope, 'RespectASO did not answer. Try again.');
            });
    });


    // Text typed into a group of boxes and not sent yet is kept on the server for this visitor,
    // so a reload of the page (choosing an image, another language) draws it again.
    var group = document.querySelector('[data-notes-key][data-typed-url]');
    if (group) {
        var timer = null;
        var keep = keepTyped = function () {
            clearTimeout(timer);
            var typed = {};
            group.querySelectorAll('textarea[data-note]').forEach(function (box) {
                if (box.value !== box.defaultValue || box.hasAttribute('data-typed')) { typed[box.dataset.note] = box.value; }
            });
            return fetch(group.dataset.typedUrl, {
                method: 'POST', keepalive: true,
                headers: {'X-CSRFToken': csrf, 'Content-Type': 'application/json'},
                body: JSON.stringify({key: group.dataset.notesKey, notes: typed})
            }).catch(function () {});
        };
        // Before any button on the page posts (and may reload it), the text is kept first.
        document.addEventListener('click', function (event) {
            if (event.target.closest('[data-store-post]')) { keep(); }
        }, true);
        group.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(keep, 400); });
        group.addEventListener('change', keep);
    }

    function previewFailed(img) {
        img.classList.add('hidden');
        var tile = img.parentNode.querySelector('[data-preview-failed]');
        if (tile) { tile.classList.remove('hidden'); tile.classList.add('inline-flex'); }
    }
    document.querySelectorAll('img[data-preview]').forEach(function (img) {
        if (img.complete && img.naturalWidth === 0) { previewFailed(img); return; }
        img.addEventListener('error', function () { previewFailed(img); });
    });

    var go = document.querySelector('[data-language-go]');
    if (go) {
        go.addEventListener('click', function () {
            var menu = document.querySelector('[data-language-switch]');
            keepTyped().then(function () { if (menu) { window.location.href = menu.value; } });
        });
    }
})();
