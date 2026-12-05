"""Read the Ken French daily factor file and convert returns to decimals."""

import csv

import pandas as pd


def read_daily_factors(path):
    """Extract the dated daily rows, skipping the source's preamble and footer."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    header = next(i for i, row in enumerate(rows) if "Mkt-RF" in row and "RF" in row)
    market_column = rows[header].index("Mkt-RF")
    risk_free_column = rows[header].index("RF")
    records = []
    for row in rows[header + 1 :]:
        date = row[0].strip() if row else ""
        if len(date) == 8 and date.isascii() and date.isdigit():
            records.append((date, row[market_column], row[risk_free_column]))
    if not records:
        raise ValueError("The daily factor file contains no dated rows")
    factors = pd.DataFrame(records, columns=["date", "market_excess", "risk_free"])
    factors["date"] = pd.to_datetime(factors["date"], format="%Y%m%d")
    factors = factors.set_index("date", verify_integrity=True).sort_index()
    factors = factors.astype(float).replace([-99.99, -999], float("nan")) / 100
    if factors.isna().any().any():
        raise ValueError("Missing daily returns in the factor file")
    return factors
