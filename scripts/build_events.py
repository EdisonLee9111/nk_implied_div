"""Ex-date event study and front-leg timing-noise tables (see src/events.py).

    python scripts/build_events.py

Inputs: output/implied_panel.csv, data/interim/nikkei225_daily.csv.
Outputs (output/):
    event_study.csv       one row per quarterly ex-date: Nikkei booked on the
                          ex-date, futures pre/post medians of resid_front,
                          market - booked, the one-day version, and how far
                          the day before the ex-date sits above the pre median
    event_paths.csv       resid_front by day relative to each ex-date
    noise_summary.csv     daily-change SD, lag-1 autocorrelation and the
                          i.i.d.-noise SD for the front leg and the spread
    noise_by_range.csv    robust SD of daily changes by quintile of the
                          index's intraday range (high - low) / close
    noise_gap.csv         detrended resid_front vs next day's opening gap
    day_before.csv        resid_front on the day before every monthly
                          ex-date minus the median of the 4 days before
                          that, plus the same statistic on every panel day
                          (placebo)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.calendar_jp import ex_date, prev_bd  # noqa: E402
from src.events import (  # noqa: E402
    add_residuals, daily_changes, detrend, event_rows, event_stats,
    last_vs_preceding, next_open_gap, noise_estimate, quarterly_ex_dates, robust_sd,
)

OUT = ROOT / "output"
K = 5


def monthly_ex_neighbourhood(panel: pd.DataFrame) -> set:
    """Every monthly ex-date in the panel and the business day before it."""
    days = set(panel["trade_date"])
    first, last = min(days), max(days)
    out = set()
    y, m = first.year, first.month
    while (y, m) <= (last.year, last.month):
        e = ex_date(y, m)
        out |= {e, prev_bd(e)}
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out & days


def main() -> int:
    panel = add_residuals(pd.read_csv(OUT / "implied_panel.csv"))
    nk = pd.read_csv(ROOT / "data" / "interim" / "nikkei225_daily.csv")

    # --- event study
    events = quarterly_ex_dates(panel, K)
    ev = pd.DataFrame([event_stats(panel, e, K) for e in events])
    paths = pd.concat([event_rows(panel, e, K)[["trade_date", "rel", "c1",
                       "div_front", "booked_front", "resid_front"]]
                       .assign(ex_date=e) for e in events])
    ev.to_csv(OUT / "event_study.csv", index=False)
    paths.to_csv(OUT / "event_paths.csv", index=False)

    # --- day before the ex-date, all months, vs placebo
    ps = panel.sort_values("trade_date").reset_index(drop=True)
    pos = {d: i for i, d in enumerate(ps["trade_date"])}
    db = []
    for i in range(len(ps)):
        db.append({"trade_date": ps.loc[i, "trade_date"], "kind": "placebo",
                   "ex_date": None, "excess": last_vs_preceding(ps, i, K)})
    y, m = ps["trade_date"].iloc[0].year, ps["trade_date"].iloc[0].month
    last = ps["trade_date"].iloc[-1]
    while (y, m) <= (last.year, last.month):
        e = ex_date(y, m)
        if e in pos and pos[e] > 0:
            i = pos[e] - 1
            db.append({"trade_date": ps.loc[i, "trade_date"],
                       "kind": "quarterly" if m % 3 == 0 else "other month",
                       "ex_date": e, "excess": last_vs_preceding(ps, i, K)})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    db = pd.DataFrame(db).dropna(subset=["excess"])
    db.to_csv(OUT / "day_before.csv", index=False)
    db_sum = db.groupby("kind")["excess"].agg(
        n="count", mean="mean", median="median",
        share_pos=lambda x: (x > 0).mean())

    # --- noise
    drop = monthly_ex_neighbourhood(panel)
    noise = pd.DataFrame([noise_estimate(panel, c, drop)
                          for c in ("resid_front", "resid_window")])
    noise.to_csv(OUT / "noise_summary.csv", index=False)

    rng = nk.assign(date=pd.to_datetime(nk["date"]).dt.date)
    rng = pd.Series(((rng["high"] - rng["low"]) / rng["close"] * 100).values,
                    index=rng["date"])
    rows = []
    for col in ("resid_front", "resid_window"):
        dc = daily_changes(panel, col)
        bad = dc["trade_date"].isin(drop)
        dc.loc[bad | bad.shift(fill_value=False), "d"] = np.nan
        dc["range_pct"] = dc["trade_date"].map(rng)
        dc = dc.dropna(subset=["d", "range_pct"])
        dc["bin"] = pd.qcut(dc["range_pct"], 5, labels=False) + 1
        for b, g in dc.groupby("bin"):
            rows.append({"series": col, "range_quintile": int(b),
                         "range_pct_lo": g["range_pct"].min(),
                         "range_pct_hi": g["range_pct"].max(),
                         "n": len(g), "robust_sd_change": robust_sd(g["d"])})
    byr = pd.DataFrame(rows)
    byr.to_csv(OUT / "noise_by_range.csv", index=False)

    gap = next_open_gap(nk)
    p = panel.sort_values("trade_date").copy()
    p.loc[p["trade_date"].isin(drop), "resid_front"] = np.nan
    p["dev_front"] = p.groupby("c1")["resid_front"].transform(detrend)
    p["next_gap"] = p["trade_date"].map(gap)
    g = p.dropna(subset=["dev_front", "next_gap"])
    slope, icpt = np.polyfit(g["dev_front"], g["next_gap"], 1)
    corr = float(np.corrcoef(g["dev_front"], g["next_gap"])[0, 1])
    g[["trade_date", "c1", "resid_front", "dev_front", "next_gap"]].to_csv(
        OUT / "noise_gap.csv", index=False)

    with pd.option_context("display.width", 200, "display.precision", 2):
        print("EVENT STUDY (index points; + = futures priced more than Nikkei booked)")
        print(ev.to_string(index=False))
        print("\nDAY BEFORE EX-DATE (resid_front minus median of 4 prior days)")
        print(db_sum.to_string())
        print("\nNOISE")
        print(noise.to_string(index=False))
        print("\nNOISE BY INTRADAY RANGE")
        print(byr.to_string(index=False))
        print(f"\nnext-open gap on detrended resid_front: slope {slope:.2f}, "
              f"corr {corr:.2f}, n {len(g)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
