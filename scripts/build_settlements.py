"""Parse every OSE daily report in data/raw/ose_daily/ into two tables:

    data/interim/ose_settlements.csv      one row per (trade_date, product, contract)
    data/interim/ose_reference_index.csv  Nikkei 225 / TOPIX OHLC printed in the report

    python scripts/build_settlements.py [--workers 8]

Raw files are only read. A file that fails to parse is listed and skipped;
the script exits non-zero if any did.
"""
from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ose_report import parse_report  # noqa: E402

RAW_DIR = ROOT / "data" / "raw" / "ose_daily"
OUT_DIR = ROOT / "data" / "interim"


def _parse(path: Path):
    try:
        return path.name, *parse_report(path), None
    except Exception as exc:  # report every bad file, not just the first
        return path.name, [], [], f"{type(exc).__name__}: {exc}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    args = ap.parse_args()

    files = sorted(p for p in RAW_DIR.iterdir() if p.suffix.lower() in (".pdf", ".zip"))
    print(f"Parsing {len(files)} files with {args.workers} workers")
    rows, refs, failed = [], [], []
    with ProcessPoolExecutor(args.workers) as pool:
        for i, (name, r, ref, err) in enumerate(pool.map(_parse, files, chunksize=4), 1):
            rows += r
            refs += ref
            if err:
                failed.append((name, err))
                print(f"  ! {name}: {err}", file=sys.stderr)
            if i % 50 == 0:
                print(f"  {i}/{len(files)}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    settle = pd.DataFrame(rows).sort_values(["trade_date", "product", "contract_month"])
    settle.to_csv(OUT_DIR / "ose_settlements.csv", index=False)
    ref = pd.DataFrame(refs).sort_values(["trade_date", "index"])
    ref.to_csv(OUT_DIR / "ose_reference_index.csv", index=False)

    print(f"{len(settle)} settlement rows, {settle.trade_date.nunique()} days, "
          f"{settle.trade_date.min()} .. {settle.trade_date.max()}")
    print(settle.groupby("product").size().to_string())
    print(f"{len(ref)} reference-index rows")
    if failed:
        print(f"{len(failed)} files failed", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
