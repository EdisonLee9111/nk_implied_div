"""Algebra tests on hand-built toy inputs.

These numbers are test fixtures that check the formulas recover a known
answer. They are never written to output/ and are not results.
"""
import numpy as np

from src.implied import (
    forward_rate, fv_implied_dividend, implied_financing_spread,
    pv_implied_dividend, window_dividend, window_rate_sensitivity_per_bp,
)

R, T1, T2 = 0.005, 0.25, 0.50
D_EARLY, TAU_EARLY = 20.0, 0.10      # ex-date before T1
D_WIN, TAU_WIN = 300.0, 0.30         # ex-date inside (T1, T2]


def toy_futures(spot, r1=R, r2=R, r_div=R):
    # one discount curve: dividends are discounted at r_div in both contracts
    pv_early = D_EARLY * np.exp(-r_div * TAU_EARLY)
    pv_win = D_WIN * np.exp(-r_div * TAU_WIN)
    f1 = (spot - pv_early) * np.exp(r1 * T1)
    f2 = (spot - pv_early - pv_win) * np.exp(r2 * T2)
    return f1, f2


def test_single_contract_recovers_fv_and_pv():
    s = 60_000.0
    f1, _ = toy_futures(s)
    assert np.isclose(fv_implied_dividend(s, f1, R, T1), D_EARLY * np.exp(R * (T1 - TAU_EARLY)))
    assert np.isclose(pv_implied_dividend(s, f1, R, T1), D_EARLY * np.exp(-R * TAU_EARLY))


def test_window_dividend_is_spot_free():
    expected = D_WIN * np.exp(R * (T2 - TAU_WIN))
    for s in (40_000.0, 60_000.0, 80_000.0):
        f1, f2 = toy_futures(s)
        assert np.isclose(window_dividend(f1, f2, R, T2 - T1), expected)


def test_forward_rate_with_upward_curve():
    r1, r2 = 0.004, 0.006
    f1, f2 = toy_futures(60_000.0, r1, r2)
    fwd = forward_rate(r1, T1, r2, T2)
    assert np.isclose(window_dividend(f1, f2, fwd, T2 - T1), D_WIN * np.exp(r2 * T2 - R * TAU_WIN))


def test_financing_spread_recovered():
    s, b = 60_000.0, 0.002
    f1, _ = toy_futures(s)
    # second contract priced with carry R + b over (T1, T2]
    f2 = f1 * np.exp((R + b) * (T2 - T1)) - D_WIN * np.exp(R * (T2 - TAU_WIN))
    ref = D_WIN * np.exp(R * (T2 - TAU_WIN))
    assert np.isclose(implied_financing_spread(f1, f2, ref, R, T2 - T1), b)
    # the first-order version is within ~0.2% of b at these magnitudes
    approx = (ref - window_dividend(f1, f2, R, T2 - T1)) / (f1 * (T2 - T1))
    assert np.isclose(approx, b, rtol=5e-3)


def test_rate_sensitivity_magnitude():
    # 3-month window at F~65,000: about 1.6 points per bp, ~40 points per 25bp
    assert 1.5 < window_rate_sensitivity_per_bp(65_000.0, 0.0075, 0.25) < 1.7
