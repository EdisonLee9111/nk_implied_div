"""Daily implied-dividend panel: pure functions on already-parsed tables.

One row per OSE trade date t (business days only):

    front leg   div_front  = S*exp(r*tau1) - F1     FV at T1 of D, ex-date in (t, T1]
    spread      div_window = F1*exp(r*dtau) - F2    FV at T2 of D, ex-date in (T1, T2]

with F1, F2 the settlements of the two nearest quarterly Nikkei 225 Large
contracts, S the Nikkei 225 close, r the TONA known on t (flat curve, so the
forward rate equals r) and ACT/365 year fractions to the SQ dates.

Quarter-end settlement days are kept as rows but every implied column is NaN:
JSCC sets all settlements to its theoretical price that day (see
src/calendar_jp.py).

Benchmark: dividends Nikkei booked in the Nikkei 225 Expected Dividend Index
over the same ex-date window. The index of year y accumulates dividends of
ex-dates in calendar year y, booked on the ex-date, so the amount booked on
date d is the day-on-day change of the year-d.year series. Summing over a
window also picks up Nikkei's revisions of earlier forecasts of the same year
made inside the window (a few points a year). The benchmark is nominal; the
futures give FV at the SQ date, which at TONA ~1% differs by < 0.3%.
Both benchmarks are summed up to the data end, with booked_front_complete /
booked_window_complete False if that falls before T1 / T2.

Robustness (add_realised): the flat known TONA ignores rate moves the market
expects; over the sample the BoJ raised rates inside two windows. The same
two measures are recomputed with the TONA actually realised, compounded,
over [t, T1) (front leg) and [T1, T2) (spread): r_front_real, fwd_real,
div_front_real, div_window_real. This is ex post (perfect foresight of the
overnight path, no term premium), so it brackets, with the known-rate
version, what a forward curve from the day would give.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from src.calendar_jp import (
    front_quarterly_contracts, is_business_day, is_quarter_end_settlement_day,
    last_trading_day, sq_date, year_frac,
)
from src.implied import (
    fv_implied_dividend, window_dividend, window_rate_sensitivity_per_bp,
)
from src.tona import realised_rate

FUT_PRODUCT = "Nikkei225Futures"
IMPLIED_COLS = ["div_front", "div_window", "window_bp_sens"]


def booked_daily(div: pd.DataFrame, index: str = "expected") -> pd.Series:
    """Amount booked on each date: change of the series for that date's year.

    `div` has columns date, index, year, close (data/interim/
    nikkei_dividend_indices.csv). A year series that has no earlier value
    starts from 0. Returns a Series indexed by date (datetime.date), sorted.
    """
    x = div[div["index"] == index].copy()
    x["date"] = pd.to_datetime(x["date"]).dt.date
    x = x.sort_values(["year", "date"])
    x["booked"] = x.groupby("year")["close"].diff().fillna(x["close"])
    own = x[x["year"] == x["date"].map(lambda d: d.year)]
    return own.set_index("date")["booked"].sort_index()


def booked_between(booked: pd.Series, a: date, b: date,
                   strict: bool = True) -> float:
    """Sum booked over dates in (a, b]. NaN if the data start after a, or
    (strict) stop before b; with strict=False the sum runs to the data end,
    and is NaN only if the data stop at or before a (window not begun)."""
    if len(booked) == 0 or booked.index[0] > a or booked.index[-1] <= a:
        return np.nan
    if strict and booked.index[-1] < b:
        return np.nan
    idx = booked.index
    mask = (idx > a) & (idx <= b)
    return float(booked[mask].sum())


def _contract_row(day: pd.DataFrame, y: int, m: int) -> pd.Series:
    rows = day[day["contract_month"] == y * 100 + m]
    if len(rows) != 1:
        raise ValueError(f"{len(rows)} settlement rows for {y}{m:02d} on "
                         f"{day['trade_date'].iloc[0]}")
    row = rows.iloc[0]
    ltd = pd.Timestamp(row["last_trading_day"]).date()
    if ltd != last_trading_day(y, m):
        raise ValueError(f"LTD mismatch for {y}{m:02d}: OSE {ltd}, "
                         f"calendar {last_trading_day(y, m)}")
    return row


def build_panel(settle: pd.DataFrame, spot: pd.Series, rate: pd.Series,
                booked: pd.Series | None = None) -> pd.DataFrame:
    """Assemble the panel.

    settle  ose_settlements.csv rows (any products; Large futures are picked)
    spot    Nikkei 225 close indexed by trade date (datetime.date)
    rate    TONA known on the trade date, decimal, indexed by datetime.date
    booked  output of booked_daily(), or None to skip the benchmark
    """
    fut = settle[settle["product"] == FUT_PRODUCT].copy()
    fut["trade_date"] = pd.to_datetime(fut["trade_date"]).dt.date
    rows = []
    for t, day in fut.groupby("trade_date", sort=True):
        if not is_business_day(t):
            continue
        if t not in spot.index or t not in rate.index:
            raise ValueError(f"missing spot or rate on {t}")
        (y1, m1), (y2, m2) = front_quarterly_contracts(t, 2)
        c1, c2 = _contract_row(day, y1, m1), _contract_row(day, y2, m2)
        sq1, sq2 = sq_date(y1, m1), sq_date(y2, m2)
        tau1, tau2 = year_frac(t, sq1), year_frac(t, sq2)
        s, r = float(spot[t]), float(rate[t])
        f1, f2 = float(c1["settlement"]), float(c2["settlement"])
        dtau = tau2 - tau1
        qe = is_quarter_end_settlement_day(t)
        row = {
            "trade_date": t, "spot": s, "r": r, "qe_settlement_day": qe,
            "c1": y1 * 100 + m1, "sq1": sq1, "tau1": tau1, "f1": f1,
            "vol1": c1["volume"], "oi1": c1["open_interest"],
            "c2": y2 * 100 + m2, "sq2": sq2, "tau2": tau2, "f2": f2,
            "vol2": c2["volume"], "oi2": c2["open_interest"],
            "div_front": fv_implied_dividend(s, f1, r, tau1),
            "div_window": window_dividend(f1, f2, r, dtau),
            "window_bp_sens": window_rate_sensitivity_per_bp(f1, r, dtau),
        }
        if qe:
            for k in IMPLIED_COLS:
                row[k] = np.nan
        if booked is not None:
            row["booked_front"] = booked_between(booked, t, sq1, strict=False)
            row["booked_front_complete"] = bool(booked.index[-1] >= sq1)
            row["booked_window"] = booked_between(booked, sq1, sq2, strict=False)
            row["booked_window_complete"] = bool(booked.index[-1] >= sq2)
        rows.append(row)
    return pd.DataFrame(rows)


def add_realised(panel: pd.DataFrame, obs: list[dict]) -> pd.DataFrame:
    """Panel with the realised-TONA columns (see module docstring).

    obs  TONA observations [{date, tona_pct}] in date order. Rows whose
         period is not yet covered by the data, and quarter-end settlement
         days, get NaN.
    """
    panel = panel.copy()
    front, window = {}, {}
    rf, rw = [], []
    for t, sq1, sq2 in zip(panel["trade_date"], panel["sq1"], panel["sq2"]):
        if (t, sq1) not in front:
            front[(t, sq1)] = realised_rate(obs, t, sq1)
        if (sq1, sq2) not in window:
            window[(sq1, sq2)] = realised_rate(obs, sq1, sq2)
        rf.append(front[(t, sq1)])
        rw.append(window[(sq1, sq2)])
    panel["r_front_real"] = rf
    panel["fwd_real"] = rw
    dtau = panel["tau2"] - panel["tau1"]
    panel["div_front_real"] = fv_implied_dividend(
        panel["spot"], panel["f1"], panel["r_front_real"], panel["tau1"])
    panel["div_window_real"] = window_dividend(
        panel["f1"], panel["f2"], panel["fwd_real"], dtau)
    qe = panel["qe_settlement_day"].astype(bool)
    panel.loc[qe, ["div_front_real", "div_window_real"]] = np.nan
    return panel
