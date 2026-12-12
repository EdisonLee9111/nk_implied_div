"""Figures from output/implied_panel.csv and output/window_summary.csv.

    python scripts/plot_panel.py

Writes to output/figures/:
    window_vs_booked.png    per ex-date window: spread-implied dividend
                            (median, interquartile range of the last 20
                            usable days before T1) vs the dividends Nikkei
                            booked in the Expected Dividend Index, and the
                            same window priced off the dividend futures
                            over the same days
    spread_daily.png        daily spread-implied dividend, with each window's
                            booked amount as a reference step
    implied_basis.png       financing basis over TONA that closes the gap,
                            against Nikkei booked and against the dividend
                            futures, with the known and the realised TONA
    div_futures_annual.png  dividend-futures settlement per contract year
                            vs the final dividend total

Colours: blue = index-futures-implied, orange = Nikkei booked, aqua =
dividend futures, everywhere. The numbers behind every figure are in
window_summary.csv and div_futures_annual.csv (table view).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
FIG = OUT / "figures"

IMPLIED = "#257de0"
BOOKED = "#f47230"
DIVFUT = "#00b894"
IMPLIED_LIGHT = "#84b9f3"   # same hue, lighter step: realised-rate variant
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "legend.frameon": False,
    "figure.dpi": 100, "savefig.dpi": 200,
})


def _label(c: int) -> str:
    return f"{str(c)[:4]}-{str(c)[4:]}"


def window_labels(s: pd.DataFrame) -> list[str]:
    return [f"{_label(int(a))}\n→{_label(int(b))}"
            for a, b in (w.split("->") for w in s["window"])]


def fig_window_vs_booked(s: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    x = range(len(s))
    lo = s["div_window_median"] - s["div_window_p25"]
    hi = s["div_window_p75"] - s["div_window_median"]
    ax.errorbar([i - 0.2 for i in x], s["div_window_median"], yerr=[lo, hi],
                fmt="o", ms=7, color=IMPLIED, ecolor=IMPLIED, elinewidth=2,
                capsize=0, label="Index-futures spread (median, IQR of last 20 days before T1)")
    dlo = s["df_window_median"] - s["df_window_p25"]
    dhi = s["df_window_p75"] - s["df_window_median"]
    ax.errorbar(list(x), s["df_window_median"], yerr=[dlo, dhi], fmt="^", ms=7,
                color=DIVFUT, ecolor=DIVFUT, elinewidth=2, capsize=0,
                label="Dividend futures, same days (median, IQR)")
    done = s["booked_complete"]
    part = ~done & s["booked_window"].notna()
    xs = [i + 0.2 for i in x]
    ax.plot([v for v, d in zip(xs, done) if d], s.loc[done, "booked_window"],
            "D", ms=7, color=BOOKED, label="Booked in Nikkei Expected Dividend Index")
    ax.plot([v for v, d in zip(xs, part) if d], s.loc[part, "booked_window"],
            "D", ms=7, mfc="white", mec=BOOKED, mew=1.8,
            label="Booked so far (window not finished)")
    for i, (m, b) in enumerate(zip(s["div_window_median"], s["booked_window"])):
        ax.annotate(f"{m:.0f}", (i - 0.2, m), xytext=(-6, 0),
                    textcoords="offset points", ha="right", va="center",
                    fontsize=7.5, color=TEXT)
        if pd.isna(b):
            continue
        ax.annotate(f"{b:.0f}", (i + 0.2, b), xytext=(6, 0),
                    textcoords="offset points", ha="left", va="center",
                    fontsize=7.5, color=TEXT)
    ax.axhline(0, color=TEXT2, lw=0.8)
    ax.set_xticks(list(x), window_labels(s), fontsize=7.5)
    ax.grid(axis="x", visible=False)
    ax.set_xlim(-0.7, len(s) - 0.3)
    ax.set_ylabel("Index points (FV at T2)")
    ax.set_title("Nikkei 225 dividends by ex-date window (T1, T2]: index futures, "
                 "dividend futures, Nikkei booked", loc="left", fontsize=10,
                 color=TEXT)
    ax.legend(loc="upper left", fontsize=7.5, ncol=1)
    fig.text(0.01, 0.01, "Window = ex-dates between consecutive quarterly SQ dates. "
             "Implied = F1·exp(rΔT) − F2, nearest two Large contracts, TONA.\n"
             "Index futures price a net figure (dividends after tax minus financing basis); "
             "dividend futures price gross dividends.\nDividend futures: annual prices "
             "split across windows with Nikkei's booked split (src/div_futures.py); "
             "only for windows Nikkei has finished.",
             fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIG / "window_vs_booked.png")
    plt.close(fig)


def fig_spread_daily(p: pd.DataFrame) -> None:
    p = p.copy()
    p["trade_date"] = pd.to_datetime(p["trade_date"])
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ok = p.dropna(subset=["div_window"])
    first = True
    for _, g in ok.groupby("c1"):
        ax.plot(g["trade_date"], g["div_window"], "-", lw=1, color=IMPLIED,
                alpha=0.9, label="Futures-implied, daily" if first else None)
        bw = g["booked_window"].iloc[-1]
        if pd.isna(bw):
            continue
        ls = "-" if g["booked_window_complete"].iloc[-1] else "--"
        ax.plot([g["trade_date"].iloc[0], g["trade_date"].iloc[-1]], [bw, bw],
                ls, lw=2, color=BOOKED,
                label="Booked in Expected Dividend Index (dashed: so far)" if first else None)
        first = False
    ax.axhline(0, color=TEXT2, lw=0.8)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(3, 6, 9, 12)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.set_ylabel("Index points (FV at T2)")
    ax.set_title("Spread-implied dividend for the next window, by trade date",
                 loc="left", fontsize=10, color=TEXT)
    ax.legend(loc="upper left", fontsize=7.5)
    fig.text(0.01, 0.01, "Each segment = days on which the window (next SQ, the "
             "one after] is priced; it rolls at each SQ. Quarter-end settlement "
             "days removed.\nSettlements are asynchronous last trades, so single "
             "days are noisy. The last window has not begun: no booked value yet.", fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIG / "spread_daily.png")
    plt.close(fig)


def fig_basis(s: pd.DataFrame) -> None:
    s = s.dropna(subset=["implied_basis_bp"]).reset_index(drop=True)
    fig, axes = plt.subplots(1, 2, figsize=(9, 4), sharey=True)
    x = range(len(s))
    w = 0.38
    panels = (("vs Nikkei booked", "implied_basis_bp", "implied_basis_real_bp"),
              ("vs dividend futures, same days", "implied_basis_df_bp",
               "implied_basis_df_real_bp"))
    for ax, (title, known, real) in zip(axes, panels):
        for off, col, colour, label in (
                (-w / 2 - 0.01, known, IMPLIED, "TONA known on t, flat"),
                (w / 2 + 0.01, real, IMPLIED_LIGHT, "TONA realised over (T1, T2), ex post")):
            bars = ax.bar([i + off for i in x], s[col], width=w, color=colour, label=label)
            for b, v in zip(bars, s[col]):
                if pd.isna(v):
                    continue
                ax.annotate(f"{v:.0f}", (b.get_x() + b.get_width() / 2, v),
                            xytext=(0, 3), textcoords="offset points", ha="center",
                            fontsize=7.5, color=TEXT)
        ax.set_xticks(list(x), window_labels(s), fontsize=7)
        ax.grid(axis="x", visible=False)
        ax.set_title(title, loc="left", fontsize=9, color=TEXT)
    axes[0].set_ylabel("bp per year")
    axes[0].legend(loc="upper left", fontsize=7.5)
    fig.suptitle("Financing basis over TONA that reconciles the index-futures spread "
                 "with each benchmark", x=0.01, ha="left", fontsize=10, color=TEXT)
    fig.text(0.01, 0.01, "b ≈ (benchmark − spread median) / (F1·ΔT). Against Nikkei it also "
             "absorbs the market's forecast error; against the dividend futures it is\n"
             "financing basis plus dividend tax. BoJ raised TONA inside 2025-12→2026-03 "
             "and 2026-06→09. Completed windows only; 2026 windows use the\nlast 2026 "
             "dividend-futures settlement as the year total.",
             fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.1, 1, 0.95))
    fig.savefig(FIG / "implied_basis.png")
    plt.close(fig)


def fig_div_futures_annual(a: pd.DataFrame) -> None:
    a = a.copy()
    a["trade_date"] = pd.to_datetime(a["trade_date"])
    years = [y for y in (2025, 2026) if y in set(a["year"])]
    fig, axes = plt.subplots(1, len(years), figsize=(8, 3.6), sharey=False)
    for ax, y in zip(axes, years):
        g = a[a["year"] == y]
        ax.plot(g["trade_date"], g["settlement"], "-", lw=1.5, color=DIVFUT,
                label="Dividend futures settlement")
        ax.plot(g["trade_date"], g["edp_so_far"], "-", lw=1.5, color=BOOKED,
                label="Nikkei Expected Dividend Index (booked so far)")
        fin, proxy = g["final"].iloc[0], bool(g["final_proxy"].iloc[0])
        ax.axhline(fin, color=TEXT2, lw=1, ls="--" if proxy else "-")
        ax.annotate(f"{'last settlement' if proxy else 'final'} {fin:.0f}",
                    (g["trade_date"].iloc[0], fin), xytext=(0, 4),
                    textcoords="offset points", fontsize=7.5, color=TEXT2)
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%y-%m"))
        ax.set_title(f"Contract {y}12 (dividends of {y})", loc="left",
                     fontsize=9, color=TEXT)
    axes[0].set_ylabel("Index points")
    axes[0].legend(loc="lower right", fontsize=7)
    fig.suptitle("Nikkei 225 Dividend Index futures vs Nikkei's dividend indices",
                 x=0.01, ha="left", fontsize=10, color=TEXT)
    fig.text(0.01, 0.01, "Final = Nikkei 225 Dividend Index for the year once complete; "
             "2026 not complete (dashed: last settlement, 2026-12-09).\nAuction volume "
             "is near zero (trading is on J-NET); settlements are often unchanged for days.",
             fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.09, 1, 0.95))
    fig.savefig(FIG / "div_futures_annual.png")
    plt.close(fig)


def main() -> int:
    FIG.mkdir(parents=True, exist_ok=True)
    panel = pd.read_csv(OUT / "implied_panel.csv")
    summ = pd.read_csv(OUT / "window_summary.csv")
    fig_window_vs_booked(summ)
    fig_spread_daily(panel)
    fig_basis(summ)
    fig_div_futures_annual(pd.read_csv(OUT / "div_futures_annual.csv"))
    print(f"wrote 4 figures to {FIG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
