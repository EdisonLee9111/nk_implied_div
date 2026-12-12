"""Build the daily implied-dividend panel and a per-window summary.

    python scripts/build_panel.py

Inputs (data/interim/): ose_settlements.csv, ose_reference_index.csv,
tona_known.csv, nikkei_dividend_indices.csv.
Outputs (output/):
    implied_panel.csv     one row per trade date, see src/panel.py (incl.
                          the realised-TONA robustness columns); plus
                          df_window, the same window priced off the Nikkei
                          225 Dividend Index futures (src/div_futures.py)
    div_futures_annual.csv  per trade date and contract year: dividend-
                          futures settlement vs the final dividend total
    window_summary.csv    one row per ex-date window (T1, T2]: the spread
                          dividend over the window's last 20 usable days
                          before T1 (median and quartiles: two contracts'
                          settlements are last trades at different moments,
                          so single days are noisy), and the dividends Nikkei
                          booked in that window, and the dividend-futures
                          window price over the same days, splitting the
                          gap into (spread - DF) + (DF - booked); every
                          spread column also with realised TONA (*_real)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.div_futures import (  # noqa: E402
    add_df_window, annual_table, df_settlements, final_by_year, index_levels,
)
from src.panel import add_realised, booked_daily, build_panel  # noqa: E402

IN_DIR = ROOT / "data" / "interim"
OUT_DIR = ROOT / "output"
LAST_N = 20


def load_inputs():
    settle = pd.read_csv(IN_DIR / "ose_settlements.csv")
    ref = pd.read_csv(IN_DIR / "ose_reference_index.csv")
    ref = ref[ref["index"] == "Nikkei 225"]
    spot = pd.Series(ref["close"].values,
                     index=pd.to_datetime(ref["trade_date"]).dt.date)
    tona = pd.read_csv(IN_DIR / "tona_known.csv")
    rate = pd.Series(tona["r"].values,
                     index=pd.to_datetime(tona["trade_date"]).dt.date)
    div = pd.read_csv(IN_DIR / "nikkei_dividend_indices.csv")
    obs = pd.read_csv(IN_DIR / "tona.csv")
    obs["date"] = pd.to_datetime(obs["date"]).dt.date
    return settle, spot, rate, div, obs.to_dict("records")


def window_summary(panel: pd.DataFrame) -> pd.DataFrame:
    """Spread dividend for each window (c1 -> c2), last LAST_N usable days."""
    ok = panel.dropna(subset=["div_window"])
    out = []
    for (c1, c2), g in ok.groupby(["c1", "c2"], sort=True):
        tail = g.tail(LAST_N)
        dfw = tail["df_window"].dropna()
        real = tail["div_window_real"].dropna()
        out.append({
            "window": f"{c1}->{c2}", "sq1": g["sq1"].iloc[0],
            "sq2": g["sq2"].iloc[0], "n_days": len(g),
            "first_day": g["trade_date"].iloc[0],
            "last_day": g["trade_date"].iloc[-1],
            "div_window_median": tail["div_window"].median(),
            "div_window_p25": tail["div_window"].quantile(0.25),
            "div_window_p75": tail["div_window"].quantile(0.75),
            "bp_sens": tail["window_bp_sens"].mean(),
            "f1": tail["f1"].mean(),
            "booked_window": g["booked_window"].iloc[-1],
            "booked_complete": bool(g["booked_window_complete"].iloc[-1]),
            "df_window_median": dfw.median() if len(dfw) else np.nan,
            "df_window_p25": dfw.quantile(0.25) if len(dfw) else np.nan,
            "df_window_p75": dfw.quantile(0.75) if len(dfw) else np.nan,
            "df_n": len(dfw),
            "df_final_proxy": bool(tail["df_final_proxy"].any()),
            "r_known": tail["r"].mean(),
            "fwd_real": g["fwd_real"].iloc[-1],
            "div_window_real_median": real.median() if len(real) else np.nan,
            "div_window_real_p25": real.quantile(0.25) if len(real) else np.nan,
            "div_window_real_p75": real.quantile(0.75) if len(real) else np.nan,
        })
    s = pd.DataFrame(out)
    s["gap"] = (s["div_window_median"] - s["booked_window"]).where(s["booked_complete"])
    # basis over TONA that would close the gap: gap ~= -F1 * b * dT
    dtau = (pd.to_datetime(s["sq2"]) - pd.to_datetime(s["sq1"])).dt.days / 365
    s["implied_basis_bp"] = -s["gap"] / (s["f1"] * dtau) * 1e4
    # gap = (spread - DF) + (DF - booked): basis + tax, and market forecast error
    s["gap_vs_df"] = (s["div_window_median"] - s["df_window_median"]).where(s["booked_complete"])
    s["df_vs_booked"] = (s["df_window_median"] - s["booked_window"]).where(s["booked_complete"])
    s["implied_basis_df_bp"] = -s["gap_vs_df"] / (s["f1"] * dtau) * 1e4
    # robustness: realised compounded TONA over (T1, T2) instead of the known level
    s["gap_real"] = (s["div_window_real_median"] - s["booked_window"]).where(s["booked_complete"])
    s["gap_vs_df_real"] = (s["div_window_real_median"] - s["df_window_median"]).where(s["booked_complete"])
    s["implied_basis_real_bp"] = -s["gap_real"] / (s["f1"] * dtau) * 1e4
    s["implied_basis_df_real_bp"] = -s["gap_vs_df_real"] / (s["f1"] * dtau) * 1e4
    return s


def main() -> int:
    settle, spot, rate, div, obs = load_inputs()
    booked = booked_daily(div, "expected")
    panel = add_realised(build_panel(settle, spot, rate, booked), obs)
    df = df_settlements(settle)
    edp = index_levels(div, "expected")
    finals = final_by_year(div, df)
    panel = add_df_window(panel, booked, df, edp, finals)
    OUT_DIR.mkdir(exist_ok=True)
    panel.to_csv(OUT_DIR / "implied_panel.csv", index=False)
    annual_table(df, edp, finals).to_csv(OUT_DIR / "div_futures_annual.csv", index=False)
    print("final dividend totals (proxy = last DF settlement):")
    print(finals.to_string())
    summ = window_summary(panel)
    summ.to_csv(OUT_DIR / "window_summary.csv", index=False)
    n_qe = int(panel["qe_settlement_day"].sum())
    print(f"panel: {len(panel)} days ({panel.trade_date.min()} .. "
          f"{panel.trade_date.max()}), {n_qe} quarter-end days blanked")
    with pd.option_context("display.width", 250, "display.precision", 2):
        print(summ.to_string(index=False))
        cols = ["window", "r_known", "fwd_real", "div_window_median",
                "div_window_real_median", "df_window_median", "booked_window",
                "implied_basis_bp", "implied_basis_real_bp",
                "implied_basis_df_bp", "implied_basis_df_real_bp"]
        print("\nknown vs realised TONA:")
        print(summ[cols].assign(r_known=summ.r_known * 1e4,
                                fwd_real=summ.fwd_real * 1e4).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
