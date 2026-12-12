"""Parse settlement prices out of OSE daily reports (日報).

Two file formats, same page layout:

* up to 2026-01: YYYYMMDD_OSE_ALL.pdf, one PDF with every product
* from 2026-02: Daily_Report_OSE_YYYYMMDD.zip; index futures are in the
  member sif_dyr_YYYYMMDD.pdf

Each product has an "AuctionMarket" page (whole-day prices, settlement, open
interest), then later a J-NET page (off-exchange trades, no settlement). Only
the auction pages are used. The line just before "AuctionMarket" starts with
the product name, e.g. "Nikkei225Futures 2026年9月4日(金曜日)".

A contract row is
    yyyymm mm.dd code  night OHLC  day OHLC  net-change  volume strategy
    value strategy  settlement  open-interest
Net change is "+ 790" (two tokens) or a dash (one token), so fields are read
from the END of the row. Missing values print as a dash, which pdfplumber
returns as mojibake; anything that is not a number becomes None.

The Japanese text has no Unicode map in these PDFs and extracts as garbage;
the parser relies on the English labels and the numbers only.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import date
from pathlib import Path

PRODUCTS = (
    "Nikkei225Futures",
    "Nikkei225mini",
    "TOPIXFutures",
    "Nikkei225DividendIndexFutures",
)
# Reference index printed at the foot of a product page.
REFERENCE_INDEX = {"Nikkei225Futures": "Nikkei 225", "TOPIXFutures": "TOPIX"}

ROW_RE = re.compile(r"^(\d{6}) (\d\d)\.(\d\d) (\d{9}) (.+)$")
_NUM = r"([\d,]+\.\d+)"
DATE_RE = re.compile(r"(20\d{6})")


def to_number(tok: str) -> float | None:
    try:
        return float(tok.replace(",", ""))
    except ValueError:
        return None


def last_trading_date(contract_month: str, mm: str, dd: str) -> date:
    """LTD printed as mm.dd. Dividend futures settle in March of the NEXT year
    (contract 202612 shows 03.31), so a month earlier than the contract
    month means the following year."""
    y, m = int(contract_month[:4]), int(contract_month[4:])
    return date(y + (int(mm) < m), int(mm), int(dd))


def page_product(lines: list[str]) -> str | None:
    """Product name of an auction-market page, or None for any other page."""
    for i, line in enumerate(lines[1:], start=1):
        if "AuctionMarket" in line.replace(" ", ""):
            words = lines[i - 1].split()
            if words and words[0] in PRODUCTS:
                return words[0]
    return None


def parse_page(text: str) -> tuple[str | None, list[dict], dict | None]:
    """(product, contract rows, reference-index OHLC) for one page's text."""
    lines = text.splitlines()
    product = page_product(lines)
    if product is None:
        return None, [], None
    rows = []
    for line in lines:
        m = ROW_RE.match(line)
        if not m:
            continue
        cm, mm, dd, code, rest = m.groups()
        tok = rest.split()
        rows.append({
            "product": product,
            "contract_month": cm,
            "last_trading_day": last_trading_date(cm, mm, dd),
            "code": code,
            "volume": to_number(tok[-6]),
            "settlement": to_number(tok[-2]),
            "open_interest": to_number(tok[-1]),
        })
    ref = None
    if product in REFERENCE_INDEX:
        name = REFERENCE_INDEX[product]
        ref_re = re.compile(re.escape(name) + r" " + " ".join([_NUM] * 4))
        for line in lines:
            m = ref_re.search(line)
            if m:
                o, h, lo, c = (to_number(x) for x in m.groups())
                ref = {"index": name, "open": o, "high": h, "low": lo, "close": c}
    return product, rows, ref


def report_pdf_bytes(path: Path) -> bytes:
    """The PDF that holds the index-futures pages, for either file format."""
    if path.suffix.lower() == ".pdf":
        return path.read_bytes()
    with zipfile.ZipFile(path) as zf:
        # some zips (e.g. 2026-08-03) put the files in a subfolder
        names = [n for n in zf.namelist()
                 if re.fullmatch(r"sif_dyr_\d{8}\.pdf", n.rsplit("/", 1)[-1])]
        if len(names) != 1:
            raise ValueError(f"{path.name}: expected one sif_dyr_*.pdf, got {names}")
        return zf.read(names[0])


def parse_report(path: Path) -> tuple[list[dict], list[dict]]:
    """(settlement rows, reference-index rows) for one daily report file.

    Stops reading pages once every product in PRODUCTS has been seen; the
    auction pages come first, so this skips the long J-NET and options part.
    """
    import pdfplumber  # imported here so the pure parsers need no PDF library

    s = DATE_RE.search(path.name).group(1)
    trade_date = date(int(s[:4]), int(s[4:6]), int(s[6:]))
    rows, refs, seen = [], [], set()
    with pdfplumber.open(io.BytesIO(report_pdf_bytes(path))) as pdf:
        for page in pdf.pages:
            product, page_rows, ref = parse_page(page.extract_text() or "")
            if product is None or product in seen:
                continue
            seen.add(product)
            rows += [{"trade_date": trade_date, **r} for r in page_rows]
            if ref:
                refs.append({"trade_date": trade_date, **ref})
            if seen == set(PRODUCTS):
                break
    missing = set(PRODUCTS) - seen
    if missing:
        raise ValueError(f"{path.name}: no auction page for {sorted(missing)}")
    return rows, refs
