"""Ex-date event study and front-leg timing noise. Pure functions on the panel.

Residuals
---------
    resid_front  = div_front  - booked_front
    resid_window = div_window - booked_window

i.e. what the futures price minus what Nikkei booked in the Expected Dividend
Index for the same ex-date window. Both carry the financing basis (about
-F*b*tau, slowly varying) plus noise.

Event study
-----------
Around a quarterly ex-date e the front contract does not roll (the SQ before
it is two weeks earlier; the next one is ~2.5 months later). Write M for the
market's estimate of the dividends going ex on e and B for what Nikkei booked.
Before e both terms of resid_front include them, from e on neither does, so

    resid_front(pre) - resid_front(post) = M - B      (+ noise, + basis drift)

Positive: the futures priced more dividend for that ex-date than Nikkei
booked. pre/post are medians over `k` usable days on each side (post starts
at e; the quarter-end settlement day e+1 is blank in the panel).

Day before the ex-date
----------------------
`day_before_excess` = resid_front on the last cum-dividend day minus the
median of the k-1 days before it. The placebo is the same statistic on every
panel day.

Timing noise
------------
The Nikkei 225 closes at 15:30; the futures settlement is the last trade up
to 15:45. Model resid_front_t = x_t + eps_t with x_t slow and eps_t i.i.d.
(the futures' own move after 15:30, sign flipped). Then for daily changes

    Var(d) = s_x^2 + 2 s_eps^2,   Cov(d_t, d_{t-1}) = -s_eps^2

so s_eps = sqrt(-lag-1 autocovariance). The same holds for resid_window,
where eps is the gap between the two contracts' last-trade moments.
If eps is the futures move after the cash close, the next day's opening gap
of the index (open_{t+1} - close_t) should load on it: a futures rally after
15:30 lowers div_front (negative eps) and the index then opens higher.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from src.calendar_jp import QUARTERLY_MONTHS, ex_date


def add_residuals(panel: pd.DataFrame) -> pd.DataFrame:
    p = panel.copy()
    p["trade_date"] = pd.to_datetime(p["trade_date"]).dt.date
    p["resid_front"] = p["div_front"] - p["booked_front"]
    p["resid_window"] = p["div_window"] - p["booked_window"]
    return p


def quarterly_ex_dates(panel: pd.DataFrame, k: int) -> list[date]:
    """Quarterly ex-dates with at least k panel days on each side."""
    days = sorted(panel["trade_date"])
    out = []
    for y in range(days[0].year, days[-1].year + 1):
        for m in QUARTERLY_MONTHS:
            e = ex_date(y, m)
            n_pre = sum(d < e for d in days)
            n_post = sum(d >= e for d in days)
            if n_pre >= k and n_post >= k + 1:
                out.append(e)
    return out


def event_rows(panel: pd.DataFrame, e: date, k: int) -> pd.DataFrame:
    """Panel rows from k days before e to k days after (rel = 0 on e)."""
    p = panel.sort_values("trade_date").reset_index(drop=True)
    i0 = int((p["trade_date"] < e).sum())          # index of first day >= e
    if p.loc[i0, "trade_date"] != e:
        raise ValueError(f"ex-date {e} is not a panel trade date")
    w = p.iloc[max(i0 - k, 0): i0 + k + 2].copy()   # +1 for the blank QE day
    w["rel"] = np.arange(len(w)) - (i0 - max(i0 - k, 0))
    return w


def event_stats(panel: pd.DataFrame, e: date, k: int) -> dict:
    w = event_rows(panel, e, k)
    if w["c1"].nunique() != 1:
        raise ValueError(f"front contract rolls inside the window around {e}")
    pre = w.loc[w["rel"] < 0, "resid_front"].dropna()
    post = w.loc[w["rel"] >= 0, "resid_front"].dropna().head(k)
    one = w.set_index("rel")["resid_front"]
    booked_e = (w.loc[w["rel"] == -1, "booked_front"].iloc[0]
                - w.loc[w["rel"] == 0, "booked_front"].iloc[0])
    return {
        "ex_date": e, "contract": int(w["c1"].iloc[0]),
        "booked_on_ex": booked_e,
        "pre_median": pre.median(), "post_median": post.median(),
        "market_minus_booked": pre.median() - post.median(),
        "one_day": one.get(-1, np.nan) - one.get(0, np.nan),
        "day_before_excess": one.get(-1, np.nan) - pre.iloc[:-1].median(),
        "n_pre": len(pre), "n_post": len(post),
        "booked_complete": bool(w["booked_front_complete"].all()),
    }


def daily_changes(panel: pd.DataFrame, col: str) -> pd.DataFrame:
    """Day-on-day change of `col` between consecutive panel rows with the
    same front contract and both values present; also the lag-1 change."""
    p = panel.sort_values("trade_date").reset_index(drop=True)
    d = p[col].diff()
    same = p["c1"].eq(p["c1"].shift())
    d = d.where(same)
    out = pd.DataFrame({"trade_date": p["trade_date"], "d": d})
    out["d_lag"] = out["d"].shift().where(same & same.shift(fill_value=False))
    return out


def robust_sd(x) -> float:
    x = pd.Series(x).dropna()
    return float(1.4826 * (x - x.median()).abs().median())


def noise_estimate(panel: pd.DataFrame, col: str,
                   drop_dates: set | None = None) -> dict:
    """SD of daily changes and the i.i.d.-noise SD from the lag-1
    autocovariance. Changes ending on or right after a date in drop_dates
    (ex-dates) are excluded."""
    dc = daily_changes(panel, col)
    if drop_dates:
        bad = dc["trade_date"].isin(drop_dates)
        dc.loc[bad | bad.shift(fill_value=False), ["d", "d_lag"]] = np.nan
    both = dc.dropna(subset=["d", "d_lag"])
    cov1 = float(np.cov(both["d"], both["d_lag"])[0, 1])
    rho1 = float(np.corrcoef(both["d"], both["d_lag"])[0, 1])
    return {
        "series": col, "n_changes": int(dc["d"].notna().sum()),
        "sd_change": float(dc["d"].std()), "robust_sd_change": robust_sd(dc["d"]),
        "lag1_autocorr": rho1, "lag1_autocov": cov1,
        "noise_sd": float(np.sqrt(-cov1)) if cov1 < 0 else np.nan,
    }


def next_open_gap(spot_ohlc: pd.DataFrame) -> pd.Series:
    """open_{t+1} - close_t in index points, indexed by t (datetime.date)."""
    o = spot_ohlc.sort_values("date")
    g = o["open"].shift(-1) - o["close"]
    return pd.Series(g.values, index=pd.to_datetime(o["date"]).dt.date)


def detrend(series: pd.Series, half: int = 5) -> pd.Series:
    """Deviation from a centred rolling median (2*half+1 days)."""
    return series - series.rolling(2 * half + 1, center=True, min_periods=half + 1).median()


def last_vs_preceding(panel: pd.DataFrame, i: int, k: int,
                      col: str = "resid_front") -> float:
    """Value on row i minus the median of the k-1 rows before it; NaN if the
    k rows span a contract roll or have gaps. Rows sorted by trade_date."""
    if i < k - 1:
        return np.nan
    w = panel.iloc[i - k + 1: i + 1]
    if w["c1"].nunique() != 1 or w[col].isna().any():
        return np.nan
    return float(w[col].iloc[-1] - w[col].iloc[:-1].median())
