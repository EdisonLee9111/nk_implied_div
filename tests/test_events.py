"""Event-study and noise estimators on hand-built toy panels (fixtures)."""
from datetime import date

import numpy as np
import pandas as pd

from src.calendar_jp import business_days
from src.events import (
    add_residuals, event_stats, last_vs_preceding, noise_estimate,
)

E = date(2025, 3, 28)   # March 2025 ex-date


def _panel(front, booked, days):
    return add_residuals(pd.DataFrame({
        "trade_date": days, "c1": 202506, "div_front": front,
        "booked_front": booked, "div_window": 0.0, "booked_window": 0.0,
        "booked_front_complete": True,
    }))


def test_event_recovers_market_minus_booked():
    days = [d for d in business_days(date(2025, 3, 17), date(2025, 4, 11))]
    pre = np.array([d < E for d in days])
    booked = np.where(pre, 300.0 + 10, 10.0)           # Nikkei books 300 on E
    front = np.where(pre, 320.0 + 10, 10.0) - 40.0      # market expects 320, basis -40
    p = _panel(front, booked, days)
    st = event_stats(p, E, 5)
    assert np.isclose(st["booked_on_ex"], 300.0)
    assert np.isclose(st["market_minus_booked"], 20.0)
    assert np.isclose(st["one_day"], 20.0)


def test_noise_sd_from_lag1_autocovariance():
    rng = np.random.default_rng(1)
    n = 4000
    days = business_days(date(2010, 1, 4), date(2030, 1, 1))[:n]
    x = np.cumsum(rng.normal(0, 5, n))                 # slow component
    eps = rng.normal(0, 50, n)                         # i.i.d. timing noise
    p = _panel(x + eps, np.zeros(n), days)
    est = noise_estimate(p, "resid_front")
    assert abs(est["noise_sd"] - 50) < 4
    assert abs(est["lag1_autocorr"] + 0.5) < 0.05


def test_last_vs_preceding_and_roll_guard():
    days = business_days(date(2025, 3, 3), date(2025, 3, 7))
    p = _panel([1.0, 2.0, 3.0, 4.0, 14.0], np.zeros(5), days)
    assert last_vs_preceding(p, 4, 5) == 14.0 - 2.5
    p.loc[2, "c1"] = 202509
    assert np.isnan(last_vs_preceding(p, 4, 5))
