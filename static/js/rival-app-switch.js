/*
 * The app picker of Rival Tracker's header (aso_pro/rival_tracker/_header.html): each app's
 * value is the page to open, on its own store's side. A pick keeps the page's way back
 * (static/js/back-link.js).
 */
(function () {
    'use strict';
    if (!window.CountryPicker || !CountryPicker.get('rival-app-switch')) return;
    CountryPicker.onChange('rival-app-switch', function (values) {
        if (values[0]) window.location.href = window.BackLink ? window.BackLink.keep(values[0]) : values[0];
    });
})();
