"""Core no-arbitrage algebra for implied dividends. Pure functions, no I/O.

Notation
--------
S   index level (index points)
F_i futures settlement price for contract i, settling at SQ date T_i
r_i continuously compounded zero rate from t to T_i (ACT/365)
f   forward rate between T_1 and T_2:  f = (r_2 T_2 - r_1 T_1) / (T_2 - T_1)

Cost of carry with discrete dividends:
    F = (S - PV_t(D)) * exp(r T)          # NOT  S*exp(rT) - PV(D)
so the quantity recovered from one contract is the dividend value
carried forward to T, not the present value:
    FV_T(D) = S*exp(rT) - F

Calendar spread (S cancels):
    F_1 * exp(f*(T_2 - T_1)) - F_2 = FV_{T_2}( dividends with ex-date in (T_1, T_2] )
Derivation: F_1*exp(f*dT) = S*exp(r_2 T_2) - FV_{T_2}(D in (t, T_1]); subtract
F_2 = S*exp(r_2 T_2) - FV_{T_2}(D in (t, T_2]).

What the market actually prices is a NET number: if index arbitrage is
financed at f + b instead of f (b = financing / repo basis over TONA, after
stock-borrow fees), then
    window_dividend(F_1, F_2, f, dT) ~= D_window - F_1 * b * dT
so the futures alone cannot separate D from b.
"""
from __future__ import annotations

import numpy as np


def fv_implied_dividend(spot, fut, r, tau):
    """Dividends (ex-date in (t, T]) carried to T: S*exp(r*tau) - F."""
    return spot * np.exp(r * tau) - fut


def pv_implied_dividend(spot, fut, r, tau):
    """Same quantity discounted to t: S - F*exp(-r*tau)."""
    return spot - fut * np.exp(-r * tau)


def forward_rate(r1, t1, r2, t2):
    """Forward rate between t1 and t2 from two zero rates (cont. comp.)."""
    return (r2 * t2 - r1 * t1) / (t2 - t1)


def window_dividend(f1, f2, fwd, dtau):
    """FV at T_2 of dividends with ex-date in (T_1, T_2]; spot-free."""
    return f1 * np.exp(fwd * dtau) - f2


def window_rate_sensitivity_per_bp(f1, fwd, dtau):
    """Change in window_dividend (index points) per +1bp in the forward rate."""
    return f1 * dtau * np.exp(fwd * dtau) * 1e-4


def implied_financing_spread(f1, f2, window_reference, fwd, dtau):
    """Basis b over the forward rate such that, if the window's dividends equal
    a reference estimate D_ref (FV at T_2), the spread is exactly priced:
        F_2 = F_1 * exp((fwd + b) * dT) - D_ref
        b   = ln((F_2 + D_ref) / F_1) / dT - fwd
    First-order version: b ~= (D_ref - window_dividend) / (F_1 * dT).

    Positive b: futures priced as if carry costs more than the forward TONA
    (or as if dividends will come in below D_ref). Annualised decimal.
    """
    return np.log((f2 + window_reference) / f1) / dtau - fwd
