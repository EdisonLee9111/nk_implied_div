"""Parse Nikkei's daily CSVs (indexes.nikkei.co.jp → ダウンロードセンター).

Dividend indices (配当関連指数シリーズ → 日次データ):

* nikkei_stock_average_edp_daily_jp.csv  Nikkei 225 Expected Dividend Index
  (日経平均予想配当指数). Books the forecast dividend on the ex-date.
* nikkei_stock_average_dp_daily_jp.csv   Nikkei 225 Dividend Index
  (日経平均配当指数). Books the dividend when its amount is confirmed
  (AGM for year-end, earnings release for interim).

Both are Shift-JIS (CP932) with header データ日付,終値,年 and a copyright line
as the last row. Each row is (date, close, year): one index accumulates the
dividends of one calendar year of ex-dates and is quoted until early April of
the next year, when late confirmations are in. The expected index runs the
new year in parallel from early January, so a date can have two rows; the
dividend index switches years in April, one row per date. At the end both
show the same final value for the year.

Index level (日経平均株価 → 日次データ):

* nikkei_stock_average_daily_jp.csv  Nikkei 225 OHLC, header
  データ日付,終値,始値,高値,安値. Independent cross-check of the close printed
  in the OSE daily reports.
"""
from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

HEADER = ["データ日付", "終値", "年"]
CLOSE_HEADER = ["データ日付", "終値", "始値", "高値", "安値"]
CLOSE_FILE = "nikkei_stock_average_daily_jp.csv"
FILES = {
    "expected": "nikkei_stock_average_edp_daily_jp.csv",
    "dividend": "nikkei_stock_average_dp_daily_jp.csv",
}


def _data_lines(src: Path | bytes, header: list[str]) -> list[list[str]]:
    """Data rows as strings, header checked, copyright footer dropped."""
    raw = src if isinstance(src, bytes) else Path(src).read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("cp932")))
    first = next(reader)
    if first != header:
        raise ValueError(f"unexpected header {first}")
    lines = []
    for line in reader:
        if len(line) == 1 and line[0].startswith("本資料は日経の著作物"):
            continue
        if len(line) != len(header):
            raise ValueError(f"malformed row {line}")
        lines.append(line)
    return lines


def _date(s: str) -> date:
    y, m, d = map(int, s.split("/"))
    return date(y, m, d)


def _unique(rows: list[dict], *key: str) -> list[dict]:
    seen = set()
    for r in rows:
        k = tuple(r[c] for c in key)
        if k in seen:
            raise ValueError(f"duplicate row for {k}")
        seen.add(k)
    return rows


def parse_index_csv(src: Path | bytes) -> list[dict]:
    """Dividend index: [{date, year, close}] in file order. Raises on an
    unexpected header, a malformed data row, or a repeated (date, year)."""
    rows = [{"date": _date(d), "year": int(y), "close": float(c)}
            for d, c, y in _data_lines(src, HEADER)]
    return _unique(rows, "date", "year")


def parse_close_csv(src: Path | bytes) -> list[dict]:
    """Nikkei 225 level: [{date, open, high, low, close}] in file order.
    Same checks; one row per date."""
    rows = [{"date": _date(d), "open": float(o), "high": float(h), "low": float(lo),
             "close": float(c)}
            for d, c, o, h, lo in _data_lines(src, CLOSE_HEADER)]
    return _unique(rows, "date")
