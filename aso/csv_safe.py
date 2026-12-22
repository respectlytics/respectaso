"""Rows for a CSV file that a spreadsheet opens as text, never as formulas.

App and seller names come from the stores, so anyone can put a formula in one.
Excel, Numbers and Google Sheets run a cell that starts with one of
FORMULA_STARTS; a leading apostrophe makes it plain text. Numbers stay numbers.
static/js/csv-line.js does the same for the files the browser writes, and
aso/tests/test_csv_safe.py holds the two to one answer.
"""

# The wide forms count too: a Japanese or Chinese Excel reads them as the plain ones.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")


def safe_cell(value):
    if isinstance(value, str) and (
        value.startswith(FORMULA_STARTS) or value.lstrip().startswith(FORMULA_STARTS)
    ):
        return "'" + value
    return value


def safe_row(row):
    return [safe_cell(value) for value in row]
