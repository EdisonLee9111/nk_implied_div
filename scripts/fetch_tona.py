"""Download TONA (無担保コールO/N物レート（平均）, BoJ series FM01'STRDCLUCON)
from the BoJ time-series API. Standard library only.

    python scripts/fetch_tona.py --start 2024-12 --end 2026-12

Saves the API response unchanged to data/raw/tona/ (one JSON file per run,
named by range). Rates are percent per annum; non-business days are null.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
DB, CODE = "FM01", "STRDCLUCON"
UA = "Mozilla/5.0 (research script)"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "tona"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2024-12", help="YYYY-MM")
    ap.add_argument("--end", default=datetime.now().strftime("%Y-%m"), help="YYYY-MM")
    args = ap.parse_args()

    query = {"format": "json", "lang": "en", "db": DB, "code": CODE,
             "startDate": args.start.replace("-", ""), "endDate": args.end.replace("-", "")}
    with urlopen(Request(f"{API}?{urlencode(query)}", headers={"User-Agent": UA}), timeout=60) as resp:
        raw = resp.read()
    body = json.loads(raw)
    if body.get("STATUS") != 200 or body.get("NEXTPOSITION"):
        raise SystemExit(f"Unexpected response: {body.get('STATUS')} {body.get('MESSAGE')} "
                         f"next={body.get('NEXTPOSITION')}")
    values = body["RESULTSET"][0]["VALUES"]
    obs = [(d, v) for d, v in zip(values["SURVEY_DATES"], values["VALUES"]) if v is not None]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    target = OUT_DIR / f"boj_{DB}_{CODE}_{query['startDate']}_{query['endDate']}.json"
    target.write_bytes(raw)
    print(f"{len(obs)} observations, {obs[0][0]} .. {obs[-1][0]}, last {obs[-1][1]}%")
    print("Saved", target)


if __name__ == "__main__":
    main()
