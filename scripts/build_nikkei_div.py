"""Parse the Nikkei CSVs in data/raw/ into two tables:

    data/interim/nikkei_dividend_indices.csv  one row per (date, index, year)
    data/interim/nikkei225_daily.csv          Nikkei 225 OHLC, one row per date

    python scripts/build_nikkei_div.py

index is "expected" (Nikkei 225 Expected Dividend Index) or "dividend"
(Nikkei 225 Dividend Index); year is the calendar year of ex-dates the
value accumulates. Raw files are only read.

If data/interim/ose_reference_index.csv exists, the Nikkei 225 OHLC is
compared with the one printed in the OSE reports on common dates; the script
exits non-zero if any value differs by more than 0.005.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.nikkei_div import CLOSE_FILE, FILES, parse_close_csv, parse_index_csv  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "interim"
OHLC = ["open", "high", "low", "close"]


def cross_check(nk: pd.DataFrame) -> int:
    """Number of (date, field) mismatches against the OSE reference index."""
    path = OUT_DIR / "ose_reference_index.csv"
    if not path.exists():
        print("No ose_reference_index.csv, cross-check skipped")
        return 0
    ose = pd.read_csv(path, parse_dates=["trade_date"])
    ose = ose[ose["index"] == "Nikkei 225"].rename(columns={"trade_date": "date"})
    m = ose.merge(nk.assign(date=pd.to_datetime(nk.date)), on="date", suffixes=("_ose", "_nk"))
    bad = 0
    for c in OHLC:
        diff = (m[f"{c}_ose"] - m[f"{c}_nk"]).abs()
        bad += int((diff > 0.005).sum())
        if (diff > 0.005).any():
            print(m.loc[diff > 0.005, ["date", f"{c}_ose", f"{c}_nk"]].to_string(), file=sys.stderr)
    print(f"Cross-check vs OSE reports: {len(m)} common days, {bad} mismatches")
    return bad


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    rows = []
    for index, name in FILES.items():
        rows += [{"index": index, **r} for r in parse_index_csv(RAW_DIR / name)]
    df = pd.DataFrame(rows)[["date", "index", "year", "close"]]
    df = df.sort_values(["date", "index", "year"])
    df.to_csv(OUT_DIR / "nikkei_dividend_indices.csv", index=False)

    print(f"Dividend indices: {len(df)} rows, {df.date.min()} .. {df.date.max()}")
    summary = df.groupby(["index", "year"]).agg(
        first=("date", "min"), last=("date", "max"), n=("date", "size"), final=("close", "last"))
    print(summary.to_string())

    nk = pd.DataFrame(parse_close_csv(RAW_DIR / CLOSE_FILE))[["date", *OHLC]].sort_values("date")
    nk.to_csv(OUT_DIR / "nikkei225_daily.csv", index=False)
    print(f"Nikkei 225: {len(nk)} days, {nk.date.min()} .. {nk.date.max()}")

    if cross_check(nk):
        sys.exit(1)


if __name__ == "__main__":
    main()
