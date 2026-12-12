"""Panel assembly on hand-built toy inputs (fixtures, not results)."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.calendar_jp import last_trading_day, sq_date, year_frac
from src.panel import booked_between, booked_daily, build_panel

R = 0.01


def _div_table():
    rows = [
        ("2025-01-06", "expected", 2024, 600.0),
        ("2025-01-07", "expected", 2024, 600.0), ("2025-01-07", "expected", 2025, 0.0),
        ("2025-03-27", "expected", 2024, 599.0), ("2025-03-27", "expected", 2025, 30.0),
        ("2025-03-28", "expected", 2025, 330.0),
        ("2025-03-31", "expected", 2025, 331.0),
        ("2025-04-01", "dividend", 2025, 5.0),
    ]
    return pd.DataFrame(rows, columns=["date", "index", "year", "close"])


def test_booked_daily_uses_own_year_and_starts_from_zero():
    b = booked_daily(_div_table())
    # 2024 revision on 2025-03-27 (-1) is a prior-year series: ignored
    assert b[date(2025, 3, 27)] == 30.0
    assert b[date(2025, 3, 28)] == 300.0
    assert date(2025, 1, 6) not in b.index      # 2024 series on a 2025 date
    assert b.sum() == 331.0


def test_booked_between_half_open_and_incomplete():
    b = booked_daily(_div_table())
    assert booked_between(b, date(2025, 3, 27), date(2025, 3, 31)) == 301.0
    assert np.isnan(booked_between(b, date(2025, 3, 14), date(2025, 6, 13)))
    assert booked_between(b, date(2025, 3, 14), date(2025, 6, 13), strict=False) == 331.0
    assert np.isnan(booked_between(b, date(2024, 12, 1), date(2025, 3, 31)))
    assert np.isnan(booked_between(b, date(2025, 4, 1), date(2025, 6, 13), strict=False))


def _settle(t, f1, f2, months=((2025, 3), (2025, 6), (2025, 9))):
    rows = [(t, "Nikkei225Futures", y * 100 + m, last_trading_day(y, m).isoformat(),
             100.0, f, 1000.0) for (y, m), f in zip(months, (f1, f2, f2 - 50))]
    rows.append((t, "Nikkei225mini", 202503, last_trading_day(2025, 3).isoformat(),
                 1.0, 1.0, 1.0))
    return pd.DataFrame(rows, columns=["trade_date", "product", "contract_month",
                                       "last_trading_day", "volume", "settlement",
                                       "open_interest"])


def test_build_panel_recovers_known_dividends():
    t, s = date(2025, 2, 3), 40_000.0
    tau1, tau2 = year_frac(t, sq_date(2025, 3)), year_frac(t, sq_date(2025, 6))
    d_front, d_win = 25.0, 300.0                       # FV at T1 / T2
    f1 = s * np.exp(R * tau1) - d_front
    f2 = f1 * np.exp(R * (tau2 - tau1)) - d_win
    panel = build_panel(_settle(t.isoformat(), f1, f2),
                        pd.Series({t: s}), pd.Series({t: R}))
    row = panel.iloc[0]
    assert (row.c1, row.c2) == (202503, 202506)
    assert np.isclose(row.div_front, d_front)
    assert np.isclose(row.div_window, d_win)
    assert not row.qe_settlement_day


def test_quarter_end_day_blanked():
    t = date(2025, 3, 31)                              # last bd of March
    months = ((2025, 6), (2025, 9), (2025, 12))
    panel = build_panel(_settle(t.isoformat(), 40_000.0, 39_700.0, months),
                        pd.Series({t: 40_000.0}), pd.Series({t: R}))
    row = panel.iloc[0]
    assert row.qe_settlement_day
    assert np.isnan(row.div_front) and np.isnan(row.div_window)


def test_ltd_mismatch_raises():
    t = "2025-02-03"
    df = _settle(t, 40_000.0, 39_700.0)
    df.loc[0, "last_trading_day"] = "2025-03-12"
    with pytest.raises(ValueError, match="LTD mismatch"):
        build_panel(df, pd.Series({date(2025, 2, 3): 1.0}),
                    pd.Series({date(2025, 2, 3): R}))


def test_add_realised_uses_window_rate_and_blanks_quarter_end():
    from src.panel import add_realised
    from src.calendar_jp import business_days
    t, s = date(2025, 2, 3), 40_000.0
    sq1, sq2 = sq_date(2025, 3), sq_date(2025, 6)
    tau1, tau2 = year_frac(t, sq1), year_frac(t, sq2)
    # TONA 1% until T1, 2% from T1 on; the spread must be priced at 2%
    obs = [{"date": d, "tona_pct": 1.0 if d < sq1 else 2.0}
           for d in business_days(date(2025, 1, 6), sq2)]
    from src.tona import realised_rate
    fwd = realised_rate(obs, sq1, sq2)
    f1 = s * np.exp(R * tau1) - 25.0
    f2 = f1 * np.exp(fwd * (tau2 - tau1)) - 300.0
    panel = build_panel(_settle(t.isoformat(), f1, f2),
                        pd.Series({t: s}), pd.Series({t: R}))
    out = add_realised(panel, obs).iloc[0]
    assert fwd == pytest.approx(0.02, abs=1e-5)
    assert np.isclose(out.div_window_real, 300.0)
    assert out.div_window < 300.0 - 0.9 * 100 * out.window_bp_sens   # 1% known rate
    assert np.isclose(out.r_front_real, realised_rate(obs, t, sq1))
    qe = panel.assign(qe_settlement_day=True)
    assert np.isnan(add_realised(qe, obs).iloc[0].div_window_real)
