"""Parse the BoJ TONA download(s) in data/raw/tona/ into two tables:

    data/interim/tona.csv        date, tona_pct   (value date, as published)
    data/interim/tona_known.csv  trade_date, rate_date, r
                                 rate known at the close of each OSE trade
                                 date (previous value date), decimal

    python scripts/build_tona.py

Several JSON files may overlap; on a common date they must agree, else the
script fails. Trade dates come from data/interim/ose_reference_index.csv;
the script also fails if any trade date has no TONA observation of its own
(the two calendars should coincide) or if the latest trade date's rate
cannot be determined. Raw files are only read.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.tona import known_rate, parse_boj_json  # noqa: E402

RAW_DIR = ROOT / "data" / "raw" / "tona"
OUT_DIR = ROOT / "data" / "interim"


def load_all() -> pd.DataFrame:
    files = sorted(RAW_DIR.glob("boj_FM01_STRDCLUCON_*.json"))
    if not files:
        raise SystemExit(f"No BoJ files in {RAW_DIR}; run scripts/fetch_tona.py")
    frames = [pd.DataFrame(parse_boj_json(f)).assign(file=f.name) for f in files]
    df = pd.concat(frames, ignore_index=True)
    clash = df.groupby("date")["tona_pct"].nunique()
    if (clash > 1).any():
        print(df[df.date.isin(clash[clash > 1].index)].to_string(), file=sys.stderr)
        raise SystemExit("Overlapping BoJ files disagree")
    return df.drop_duplicates("date")[["date", "tona_pct"]].sort_values("date")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tona = load_all()
    tona.to_csv(OUT_DIR / "tona.csv", index=False)
    print(f"TONA: {len(tona)} days, {tona.date.min()} .. {tona.date.max()}, "
          f"min {tona.tona_pct.min()}%, max {tona.tona_pct.max()}%")

    changes = tona[tona.tona_pct.diff().abs() > 0.05]
    print("Moves > 5bp (policy changes, month/quarter ends):")
    print(changes.assign(prev=tona.tona_pct.shift().loc[changes.index]).to_string(index=False))

    ref = pd.read_csv(OUT_DIR / "ose_reference_index.csv", parse_dates=["trade_date"])
    trade_dates = sorted(ref.trade_date.dt.date.unique())
    missing = sorted(set(trade_dates) - set(tona.date))
    # the newest trade date's own rate may not be out yet; that is not a gap
    missing = [d for d in missing if d < tona.date.max()]
    if missing:
        raise SystemExit(f"OSE trade dates without a TONA value: {missing}")
    extra = sorted(d for d in set(tona.date) - set(trade_dates)
                   if trade_dates[0] <= d <= trade_dates[-1])
    if extra:
        print(f"TONA days that are not OSE trade dates: {extra}")

    known = pd.DataFrame(known_rate(trade_dates, tona.to_dict("records")))
    known.to_csv(OUT_DIR / "tona_known.csv", index=False)
    lag = (pd.to_datetime(known.trade_date) - pd.to_datetime(known.rate_date)).dt.days
    print(f"Known-rate table: {len(known)} trade dates, "
          f"{known.trade_date.min()} .. {known.trade_date.max()}, "
          f"lag in calendar days: {lag.value_counts().sort_index().to_dict()}")


if __name__ == "__main__":
    main()
