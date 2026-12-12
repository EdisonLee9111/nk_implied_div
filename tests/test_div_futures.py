"""Dividend-futures benchmark on hand-built toy inputs (fixtures, not results)."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.div_futures import (
    add_df_window, booked_by_year, df_settlements, df_window, final_by_year,
    index_levels, level_on,
)
from src.panel import booked_daily


def _div():
    rows = [
        # Expected Dividend Index: 2025 runs from January, 2026 from 2026-01-06
        ("2025-01-07", "expected", 2025, 0.0),
        ("2025-03-27", "expected", 2025, 30.0),
        ("2025-03-28", "expected", 2025, 330.0),      # March ex-date
        ("2025-09-26", "expected", 2025, 750.0),      # September ex-date
        ("2025-12-26", "expected", 2025, 800.0),      # December ex-date
        ("2026-01-06", "expected", 2025, 800.0), ("2026-01-06", "expected", 2026, 0.0),
        ("2026-02-25", "expected", 2026, 30.0),       # February ex-date
        ("2026-04-01", "expected", 2025, 800.0), ("2026-04-01", "expected", 2026, 30.0),
        # Dividend Index: 2025 final once 2026 starts in April
        ("2026-03-31", "dividend", 2025, 800.0),
        ("2026-04-02", "dividend", 2026, 5.0),
    ]
    return pd.DataFrame(rows, columns=["date", "index", "year", "close"])


def _settle(rows):
    return pd.DataFrame(
        [(t, "Nikkei225DividendIndexFutures", y * 100 + 12, f"{y + 1}-03-31",
          np.nan, v, 100.0) for t, y, v in rows],
        columns=["trade_date", "product", "contract_month", "last_trading_day",
                 "volume", "settlement", "open_interest"])


def test_level_on_before_start_and_future_year():
    edp = index_levels(_div())
    assert level_on(edp, 2025, date(2025, 3, 27)) == 30.0
    assert level_on(edp, 2025, date(2025, 3, 30)) == 330.0       # carried forward
    assert level_on(edp, 2026, date(2025, 12, 1)) == 0.0         # year not begun
    assert level_on(edp, 2026, date(2026, 1, 5)) == 0.0          # before series start
    assert np.isnan(level_on(edp, 2025, date(2024, 12, 1)))      # before data


def test_final_by_year_proxy_when_dividend_index_not_rolled():
    df = df_settlements(_settle([("2026-04-01", 2026, 900.0), ("2026-04-02", 2026, 910.0)]))
    f = final_by_year(_div(), df)
    assert f.loc[2025, "final"] == 800.0 and not f.loc[2025, "proxy"]
    assert f.loc[2026, "final"] == 910.0 and f.loc[2026, "proxy"]


def test_booked_by_year_splits_straddling_window():
    b = booked_daily(_div())
    parts = booked_by_year(b, date(2025, 12, 12), date(2026, 3, 13))
    assert parts == {2025: 50.0, 2026: 30.0}


def test_df_window_exact_when_market_equals_final():
    """DF at the final values: the window price equals Nikkei's booked amount."""
    div = _div()
    edp, b = index_levels(div), booked_daily(div)
    finals = pd.DataFrame({"final": [800.0, 400.0], "proxy": [False, True]},
                          index=[2025, 2026])
    parts = booked_by_year(b, date(2025, 12, 12), date(2026, 3, 13))
    row = pd.Series({2025: 800.0, 2026: 400.0})
    v, proxy = df_window(date(2025, 12, 1), parts, row, edp, finals)
    assert v == pytest.approx(80.0) and proxy


def test_df_window_scales_by_error_on_remaining_year():
    div = _div()
    edp, b = index_levels(div), booked_daily(div)
    finals = pd.DataFrame({"final": [800.0, 400.0], "proxy": [False, False]},
                          index=[2025, 2026])
    parts = booked_by_year(b, date(2025, 12, 12), date(2026, 3, 13))
    # t = 2025-06-02: E_2025 = 330, remaining 470, market expects 10 less;
    # 2026 not begun: market 440 vs final 400
    row = pd.Series({2025: 790.0, 2026: 440.0})
    v, _ = df_window(date(2025, 6, 2), parts, row, edp, finals)
    assert v == pytest.approx(50 * 460 / 470 + 30 * 1.1)
    # t = 2025-12-01: only the December ex-date (50) of 2025 remains, so the
    # December part is DF - E exactly, no scaling
    v2, _ = df_window(date(2025, 12, 1), parts, row, edp, finals)
    assert v2 == pytest.approx((790.0 - 750.0) + 30 * 1.1)


def test_df_window_nan_without_contract():
    div = _div()
    edp, b = index_levels(div), booked_daily(div)
    finals = pd.DataFrame({"final": [800.0], "proxy": [False]}, index=[2025])
    parts = booked_by_year(b, date(2025, 12, 12), date(2026, 3, 13))
    v, _ = df_window(date(2025, 12, 1), parts, pd.Series({2025: 800.0}), edp, finals)
    assert np.isnan(v)


def test_add_df_window_only_complete_windows():
    div = _div()
    edp, b = index_levels(div), booked_daily(div)
    df = df_settlements(_settle([("2025-12-01", 2025, 800.0), ("2025-12-01", 2026, 400.0)]))
    finals = pd.DataFrame({"final": [800.0, 400.0], "proxy": [False, False]},
                          index=[2025, 2026])
    t = date(2025, 12, 1)
    panel = pd.DataFrame({"trade_date": [t, t],
                          "sq1": [date(2025, 12, 12), date(2026, 3, 13)],
                          "sq2": [date(2026, 3, 13), date(2026, 6, 12)]})
    out = add_df_window(panel, b, df, edp, finals)
    assert out["df_window"].iloc[0] == pytest.approx(80.0)
    assert out["df_window_complete"].tolist() == [True, False]
    assert np.isnan(out["df_window"].iloc[1])
