"""Read pasted CSV text into a clean table of dates and closing prices.

Works with Yahoo Finance and NSE downloads, or a plain two-column
Date,Close file. Extra columns are ignored.
"""

import csv
import re

import numpy as np
import pandas as pd

from config import DATA, DATE_FORMATS

DATE_HEADER = re.compile(r"date|time", re.IGNORECASE)
CLOSE_HEADER = re.compile(r"^(close|adj\.?\s*close|close/last|price|last)$", re.IGNORECASE)
ANY_KNOWN_HEADER = re.compile(r"date|close|open|high|low|price", re.IGNORECASE)


class CSVError(ValueError):
    """The pasted text can't be turned into usable price data."""


def clean_number(text):
    """'₹2,310.50' -> 2310.5. Returns NaN if it isn't a number."""
    cleaned = re.sub(r"[^0-9.\-]", "", str(text))  # drop currency signs, commas, spaces
    try:
        return float(cleaned)
    except ValueError:
        return np.nan


def _split_rows(text):
    """Split the text into rows of fields, detecting , ; or tab as the
    separator. The csv module handles quoted fields like "2,310.50"."""
    lines = [line for line in text.strip().splitlines() if line.strip()]
    try:
        delimiter = csv.Sniffer().sniff(lines[0], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    return [[field.strip() for field in row] for row in csv.reader(lines, delimiter=delimiter)]


def _parse_dates(values):
    """Try each format in DATE_FORMATS; use the first that reads 90%+ of
    the dates. Unreadable dates become NaT (missing)."""
    for date_format in DATE_FORMATS:
        parsed = pd.to_datetime(values, format=date_format, errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return parsed
    return pd.to_datetime(values, format="mixed", dayfirst=True, errors="coerce")


def _first_numeric_column(row, skip):
    for index, value in enumerate(row):
        if index != skip and clean_number(value) > 0:
            return index
    return 1


def parse_csv(text):
    """Return (table, skipped_rows). The table has columns `date` and
    `close`, sorted oldest to newest, one row per date.

    Raises CSVError with a message the user can act on.
    """
    if not text or not text.strip():
        raise CSVError("Paste CSV data first, or load the synthetic demo data.")

    rows = _split_rows(text)
    if len(rows) < 2:
        raise CSVError("Too few rows. Paste the whole CSV, including the header line.")

    header = [field.strip('"').lower() for field in rows[0]]
    has_header = any(ANY_KNOWN_HEADER.search(field) for field in header)
    data_rows = rows[1:] if has_header else rows

    date_col = 0
    close_col = None
    if has_header:
        date_col = next((i for i, h in enumerate(header) if DATE_HEADER.search(h)), 0)
        close_col = next((i for i, h in enumerate(header) if CLOSE_HEADER.match(h)), None)
    if close_col is None:
        close_col = _first_numeric_column(data_rows[0], skip=date_col)

    def field(row, index):
        return row[index] if index < len(row) else ""

    dates = _parse_dates(pd.Series([field(row, date_col) for row in data_rows]))
    closes = pd.Series([clean_number(field(row, close_col)) for row in data_rows])

    table = pd.DataFrame({"date": dates, "close": closes})
    table = table[table["date"].notna() & (table["close"] > 0)]
    table = (
        table.drop_duplicates(subset="date", keep="last")
        .sort_values("date")
        .reset_index(drop=True)
    )

    if len(table) < DATA["min_rows"]:
        raise CSVError(
            f"Only {len(table)} valid rows found (need at least {DATA['min_rows']}). "
            "Check that the CSV has Date and Close columns. Tip: paste the file's text "
            "directly; opening it in Excel first can change the date format."
        )
    return table, len(data_rows) - len(table)


def make_demo_csv(days=500, seed=7):
    """Synthetic demo data: a random walk with a small upward drift
    (about 1.7% daily volatility), on business days. Not a real stock."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-02", periods=days)
    daily_returns = rng.normal(0.0004, 0.017, days)
    closes = 150 * np.exp(np.cumsum(daily_returns))
    lines = ["Date,Close"] + [f"{d:%Y-%m-%d},{c:.2f}" for d, c in zip(dates, closes)]
    return "\n".join(lines)
