"""Download OSE daily reports (日報) from jpx.co.jp. Run this on YOUR computer.

Standard library only (Python 3.9+). Polite: one request per second.

Step 1 - see what exists, download nothing:
    python scripts/fetch_ose_daily.py --dry-run

    Reads the month lists behind the daily-report page (JSON from 2026-01,
    HTML fragments before), walking back until a month has no list, then
    prints how many report files it found per month and the earliest and
    latest date. As of 2026-12 the free back numbers start in 2025-02.
    Files: *_OSE_ALL.pdf up to 2026-01, Daily_Report_OSE_*.zip after.

Step 2 - download a date range:
    python scripts/fetch_ose_daily.py --start 2025-02-01 --end 2026-12-08

Files go to data/raw/ose_daily/; a manifest.csv records url, file name,
size and download time. Files already present are skipped, so it can resume.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.error import HTTPError
from urllib.request import Request, urlopen

# The daily page builds its table in JavaScript from these lists.
LIST_BASE = "https://www.jpx.co.jp/automation/markets/statistics-derivatives/daily/json/"
MONTH_LIST_URL = LIST_BASE + "daily_report_monthlylist.json"
UA = "Mozilla/5.0 (research script; one request per second)"
DATE_RE = re.compile(r"(20\d{6})")
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "ose_daily"


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)


def get(url: str) -> bytes:
    req = Request(url, headers={"User-Agent": UA})
    with urlopen(req, timeout=60) as resp:
        return resp.read()


def try_get(url: str) -> bytes | None:
    """GET, or None on 404. Sleeps after every request."""
    try:
        return get(url)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    finally:
        time.sleep(1.0)


def prev_month(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[4:])
    return f"{y - 1}12" if m == 1 else f"{y}{m - 1:02d}"


def month_reports(ym: str) -> dict[str, str] | None:
    """{report_url: yyyymmdd} for one month, or None if JPX has no list for it.

    From 2026-01 the list is daily_report_YYYYMM.json (field OseAll, a zip);
    up to 2026-01 it is an HTML fragment daily_report_YYYYMM.html with PDF
    links. 2026-01 has both, each covering part of the month, so read both.
    """
    reports: dict[str, str] = {}
    raw_json = try_get(f"{LIST_BASE}daily_report_{ym}.json")
    if raw_json is not None:
        rows = json.loads(raw_json.decode("utf-8-sig")).get("TableDatas", [])
        reports.update({
            urljoin(LIST_BASE, row["OseAll"]): row["TradeDate"]
            for row in rows
            if row.get("OseAll") and row["OseAll"] != "-"
        })
    raw_html = try_get(f"{LIST_BASE}daily_report_{ym}.html")
    if raw_html is not None:
        parser = LinkParser()
        parser.feed(raw_html.decode("utf-8", errors="replace"))
        for href in parser.links:
            url = urljoin(LIST_BASE, href)
            name = urlparse(url).path.rsplit("/", 1)[-1]
            m = DATE_RE.search(name)
            if m and "OSE" in name.upper() and name.lower().endswith((".zip", ".pdf")):
                reports[url] = m.group(1)
    if raw_json is None and raw_html is None:
        return None
    return reports


def crawl(max_months: int, verbose: bool) -> dict[str, str]:
    """Return {report_url: yyyymmdd}, walking back from the latest month until
    JPX has no list for a month (free back numbers end there)."""
    months = json.loads(get(MONTH_LIST_URL).decode("utf-8-sig")).get("TableDatas", [])
    ym = max(row["Month"] for row in months)
    reports: dict[str, str] = {}
    for _ in range(max_months):
        found = month_reports(ym)
        if found is None:
            if verbose:
                print(f"  {ym}: no list, stopping")
            break
        reports.update(found)
        if verbose:
            print(f"  {ym}: {len(found)} files  (reports so far: {len(reports)})")
        ym = prev_month(ym)
    return reports


def choose_one_per_day(reports: dict[str, str]) -> dict[str, str]:
    """If a day has both a zip and *_OSE_ALL.pdf, keep the PDF (smaller)."""
    by_day: dict[str, list[str]] = {}
    for url, d in reports.items():
        by_day.setdefault(d, []).append(url)
    chosen = {}
    for d, urls in by_day.items():
        pdf = [u for u in urls if u.upper().endswith("OSE_ALL.PDF")]
        chosen[d] = (pdf or sorted(urls))[0]
    return chosen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--start", type=date.fromisoformat)
    ap.add_argument("--end", type=date.fromisoformat)
    ap.add_argument("--max-months", type=int, default=120)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    print("Reading month lists from", LIST_BASE)
    per_day = choose_one_per_day(crawl(args.max_months, args.verbose))
    if not per_day:
        print("No OSE report links found.")
        return
    days = sorted(per_day)
    print(f"Found {len(days)} report days, {days[0]} .. {days[-1]}")
    for ym, n in sorted(Counter(d[:6] for d in days).items()):
        print(f"  {ym}: {n}")
    exts = Counter(Path(urlparse(u).path).suffix.lower() for u in per_day.values())
    print("File types:", dict(exts))
    if args.dry_run:
        return

    lo = (args.start or date(1900, 1, 1)).strftime("%Y%m%d")
    hi = (args.end or date(2999, 1, 1)).strftime("%Y%m%d")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = OUT_DIR / "manifest.csv"
    new_file = not manifest.exists()
    with manifest.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(["trade_date", "url", "file", "bytes", "downloaded_at"])
        for d in days:
            if not (lo <= d <= hi):
                continue
            url = per_day[d]
            target = OUT_DIR / Path(urlparse(url).path).name
            if target.exists():
                continue
            try:
                data = get(url)
            except Exception as exc:
                print(f"  ! {d}: {exc}", file=sys.stderr)
                continue
            # write then rename, so an interrupted run never leaves a partial file
            part = target.with_name(target.name + ".part")
            part.write_bytes(data)
            part.replace(target)
            w.writerow([d, url, target.name, len(data), datetime.now().isoformat(timespec="seconds")])
            fh.flush()
            print(f"  {d}  {target.name}  {len(data)/1e6:.1f} MB")
            time.sleep(1.0)
    print("Done. Files in", OUT_DIR)


if __name__ == "__main__":
    main()
