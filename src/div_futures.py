"""Nikkei 225 Dividend Index futures (OSE) as a second, market benchmark.

The contract for year y (contract month y12) settles in March y+1 on the
final value of the Nikkei 225 Dividend Index for year y: dividends (gross,
per index unit, nominal) of all constituents with ex-dates in calendar year y.
Its settlement DF_y(t) is the market's expectation of that total on t.

Why it helps
------------
The spread-implied window dividend is a NET figure (dividends after the
arbitrageur's tax minus the financing basis over TONA), and its gap to
Nikkei's booked dividends mixes that basis with forecast error. The dividend
futures price the same dividends with no financing leg and no tax, so on the
same trade dates

    spread - booked = (spread - DF window) + (DF window - booked)
                       basis + tax            market forecast error

Turning an annual price into a window price
-------------------------------------------
DF_y is an annual total; a window (T1, T2] holds only some ex-dates, and the
Dec->Mar window straddles two years. On trade date t < T1:

    remaining_y(t)    = final_y - E_y(t)     dividends of year y still to come
    DF remaining_y(t) = DF_y(t) - E_y(t)     what the market expects of them

with E_y(t) the Nikkei 225 Expected Dividend Index for year y on t (0 before
that series starts in January): dividends of ex-dates up to t, as forecast by
Nikkei. The window's part of year y is scaled by the market's relative error
on the remaining year:

    DF window = sum_y  booked_{W,y} * DF remaining_y(t) / remaining_y(t)

booked_{W,y} is what Nikkei booked in the window for year y (src/panel.py);
the split of the year across windows is therefore ex post, the level is the
market's. Assumes the market's percentage error is the same for every
remaining ex-date of the year. For the December part of a Dec->Mar window,
when t is in late November or December, remaining_y(t) is the December
ex-date alone and the formula reduces to DF_y(t) - E_y(t): no scaling.

final_y is the last value of the Nikkei 225 Dividend Index for year y once
the index has moved on to y+1 (April). Before that, the last DF_y settlement
in the data is used as a proxy and flagged (df_final_proxy).

Caveats
-------
* Almost all dividend-futures volume is on J-NET (off-auction); the auction
  volume in the daily report is near zero and the settlement is often
  unchanged for days. Use medians over many days, as for the spread.
* DF is nominal; the spread gives FV at T2 (< 0.3% apart at TONA ~1%).
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

DF_PRODUCT = "Nikkei225DividendIndexFutures"


def df_settlements(settle: pd.DataFrame) -> pd.DataFrame:
    """Dividend-futures settlement, trade_date (datetime.date) x year."""
    x = settle[settle["product"] == DF_PRODUCT].copy()
    x["trade_date"] = pd.to_datetime(x["trade_date"]).dt.date
    x["year"] = x["contract_month"] // 100
    if (x["contract_month"] % 100 != 12).any():
        raise ValueError("dividend-futures contract month other than December")
    return x.pivot(index="trade_date", columns="year", values="settlement")


def index_levels(div: pd.DataFrame, index: str = "expected") -> pd.DataFrame:
    """Level of `index` per date (datetime.date) x year, NaN where not quoted."""
    x = div[div["index"] == index].copy()
    x["date"] = pd.to_datetime(x["date"]).dt.date
    return x.pivot(index="date", columns="year", values="close").sort_index()


def level_on(levels: pd.DataFrame, year: int, t: date) -> float:
    """Value of the year series on the last date <= t; 0 if the series has
    not started by t (the Expected Dividend Index starts a year in early
    January at 0); NaN if t is before the data."""
    if len(levels) == 0 or levels.index[0] > t:
        return np.nan
    if year > t.year:
        return 0.0
    s = levels[year].dropna() if year in levels.columns else pd.Series(dtype=float)
    s = s[s.index <= t]
    if len(s) == 0:
        return 0.0 if year == t.year else np.nan
    return float(s.iloc[-1])


def final_by_year(div: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    """Final dividend total per year: Nikkei 225 Dividend Index once it has
    moved on to the next year; otherwise the last DF settlement (proxy)."""
    dp = div[div["index"] == "dividend"].copy()
    dp["date"] = pd.to_datetime(dp["date"]).dt.date
    dp = dp.sort_values("date")
    out = {}
    years = set(dp["year"]) | set(df.columns)
    for y in sorted(years):
        later = dp[dp["year"] > y]
        own = dp[dp["year"] == y]
        if len(own) and len(later):
            out[y] = (float(own["close"].iloc[-1]), False)
        elif y in df.columns and df[y].notna().any():
            out[y] = (float(df[y].dropna().iloc[-1]), True)
    return pd.DataFrame.from_dict(out, orient="index", columns=["final", "proxy"])


def booked_by_year(booked: pd.Series, a: date, b: date) -> dict[int, float]:
    """booked_daily() amounts over dates in (a, b], split by calendar year of
    the booking date (= the year series they belong to)."""
    idx = booked.index
    x = booked[(idx > a) & (idx <= b)]
    out: dict[int, float] = {}
    for d, v in x.items():
        out[d.year] = out.get(d.year, 0.0) + float(v)
    return out


def df_window(t: date, parts: dict[int, float], df_row: pd.Series,
              edp: pd.DataFrame, finals: pd.DataFrame) -> tuple[float, bool]:
    """(DF-implied window dividend, any proxy final used) on trade date t.

    parts   booked_by_year() for the window
    df_row  dividend-futures settlements on t, indexed by year
    """
    total, proxy = 0.0, False
    for y, booked_part in parts.items():
        if booked_part == 0.0:
            continue
        if y not in df_row.index or pd.isna(df_row[y]) or y not in finals.index:
            return np.nan, proxy
        e = level_on(edp, y, t)
        remaining = finals.at[y, "final"] - e
        if not np.isfinite(e) or remaining <= 0:
            return np.nan, proxy
        total += booked_part * (float(df_row[y]) - e) / remaining
        proxy |= bool(finals.at[y, "proxy"])
    return total, proxy


def add_df_window(panel: pd.DataFrame, booked: pd.Series, df: pd.DataFrame,
                  edp: pd.DataFrame, finals: pd.DataFrame) -> pd.DataFrame:
    """Panel with df_window, df_final_proxy, df_window_complete columns for
    the spread's window (sq1, sq2]. Only complete windows (Nikkei data run
    past sq2) get a value: the scaling needs the window's booked split."""
    panel = panel.copy()
    vals, prox, comp = [], [], []
    end = booked.index[-1]
    for t, sq1, sq2 in zip(panel["trade_date"], panel["sq1"], panel["sq2"]):
        complete = end >= sq2
        comp.append(complete)
        if not complete or t not in df.index:
            vals.append(np.nan)
            prox.append(False)
            continue
        v, p = df_window(t, booked_by_year(booked, sq1, sq2), df.loc[t], edp, finals)
        vals.append(v)
        prox.append(p)
    panel["df_window"] = vals
    panel["df_final_proxy"] = prox
    panel["df_window_complete"] = comp
    return panel


def annual_table(df: pd.DataFrame, edp: pd.DataFrame,
                 finals: pd.DataFrame) -> pd.DataFrame:
    """Long table per (trade date, contract year): settlement, Nikkei's
    Expected Dividend Index so far, final total and the market's error on
    the remaining year."""
    rows = []
    for t, row in df.iterrows():
        for y, v in row.dropna().items():
            fin = finals.at[y, "final"] if y in finals.index else np.nan
            e = level_on(edp, y, t)
            rows.append({
                "trade_date": t, "year": int(y), "settlement": float(v),
                "edp_so_far": e, "final": fin,
                "final_proxy": bool(finals.at[y, "proxy"]) if y in finals.index else None,
                "error": float(v) - fin,
                "remaining_expected": float(v) - e,
                "remaining_final": fin - e,
            })
    return pd.DataFrame(rows)
