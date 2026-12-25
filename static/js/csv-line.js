/* One line of a CSV file that a spreadsheet opens as text, never as formulas.
 *
 * The browser's twin of aso/csv_safe.py: a text that starts like a formula gets
 * a leading apostrophe. Texts are quoted, numbers stay numbers, null is empty.
 *
 * Exposes: csvLine(cells) -> string
 */
(function (global) {
    'use strict';

    var FORMULA_START = /^\s*[=+\-@＝＋－＠]|^[\t\r\n]/;

    function csvCell(value) {
        if (value === null || value === undefined || value === '') { return ''; }
        if (typeof value === 'number') { return String(value); }
        var text = String(value);
        if (FORMULA_START.test(text)) { text = "'" + text; }
        return '"' + text.replace(/"/g, '""') + '"';
    }

    function csvLine(cells) {
        return cells.map(csvCell).join(',');
    }

    global.csvLine = csvLine;
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = { csvLine: csvLine };
    }
})(typeof window !== 'undefined' ? window : globalThis);
