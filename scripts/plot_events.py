"""Figures for the ex-date event study and the timing noise.

    python scripts/plot_events.py      (after scripts/build_events.py)

Writes to output/figures/:
    event_paths.png       resid_front around each quarterly ex-date, with
                          the pre / post medians whose difference is
                          market - booked
    day_before.png        resid_front on the last cum-dividend day minus the
                          median of the 4 days before: quarterly vs other
                          ex-dates, against the all-days placebo
    noise_by_range.png    robust SD of daily changes by intraday-range
                          quintile, front leg vs spread
Numbers: output/event_study.csv, day_before.csv, noise_by_range.csv.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
FIG = OUT / "figures"

IMPLIED = "#257de0"
FRONT = "#6a4ce2"
SPREAD = "#00b894"
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"
REF = "#9c9c9c"

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "legend.frameon": False, "savefig.dpi": 200,
})


def fig_event_paths(ev: pd.DataFrame, paths: pd.DataFrame, sd: float) -> None:
    # SE of a difference of two 5-day medians of i.i.d. noise (1.2533 = sqrt(pi/2))
    se = np.sqrt(2) * 1.2533 * sd / np.sqrt(5)
    n = len(ev)
    fig, axes = plt.subplots(2, 4, figsize=(9, 4.8), sharey=True, sharex=True)
    for ax, (_, e) in zip(axes.flat, ev.iterrows()):
        w = paths[paths["ex_date"] == e["ex_date"]].dropna(subset=["resid_front"])
        ax.axvline(-0.5, color=REF, lw=0.8, ls=":")
        ax.axhline(0, color=TEXT2, lw=0.6)
        ax.plot(w["rel"], w["resid_front"], "-o", color=IMPLIED, lw=1.5, ms=4)
        ax.plot([-5, -1], [e["pre_median"]] * 2, color=TEXT, lw=1.2, ls="--")
        ax.plot([0, w["rel"].max()], [e["post_median"]] * 2, color=TEXT, lw=1.2, ls="--")
        flag = "" if e["booked_complete"] else "*"
        ax.set_title(f"{e['ex_date']}  booked {e['booked_on_ex']:.0f}\n"
                     f"market − booked {e['market_minus_booked']:+.0f}{flag}",
                     fontsize=8, color=TEXT, loc="left")
        ax.grid(axis="x", visible=False)
    for ax in axes.flat[n:]:
        ax.axis("off")
    spare = axes.flat[-1]
    spare.text(0, 0.95, "Blue: front-leg implied minus Nikkei\nbooked, "
               "days relative to the\nex-date (0 = ex-date; dotted line).\n"
               "Dashed: medians of 5 days before /\nfrom the ex-date. "
               "Their gap is the\nmarket's estimate minus Nikkei's.\n\n"
               f"Front-leg noise SD ≈ {sd:.0f} pts, so a\n5-day median gap has "
               f"SE ≈ {se:.0f} pts.\n* last window 1 day short of data.",
               fontsize=7, color=TEXT2, va="top", transform=spare.transAxes)
    for ax in axes[:, 0]:
        ax.set_ylabel("Index points")
    for ax in axes[-1, :]:
        ax.set_xlabel("Trade days from ex-date")
    fig.suptitle("Front-leg implied dividend minus Nikkei booked, around "
                 "quarterly ex-dates", x=0.01, ha="left", fontsize=10, color=TEXT)
    fig.tight_layout()
    fig.savefig(FIG / "event_paths.png")
    plt.close(fig)


def fig_day_before(db: pd.DataFrame, nk: pd.DataFrame) -> None:
    rng_pct = ((nk["high"] - nk["low"]) / nk["close"] * 100).set_axis(nk["date"])
    fig, ax = plt.subplots(figsize=(7, 3.8))
    pl = db.loc[db["kind"] == "placebo", "excess"]
    lo, hi = pl.quantile([0.1, 0.9])
    ax.axhspan(lo, hi, color=GRID, alpha=0.8, lw=0)
    ax.axhline(0, color=TEXT2, lw=0.8)
    ax.text(1.45, hi, f" all days, 10–90%\n (n={len(pl)})", fontsize=7,
            color=TEXT2, va="top")
    rng = np.random.default_rng(0)
    for x, kind in enumerate(("quarterly", "other month")):
        v = db.loc[db["kind"] == kind]
        xs = x + rng.uniform(-0.12, 0.12, len(v))
        ax.plot(xs, v["excess"], "o", ms=7, color=IMPLIED, mec="white", mew=1)
        med = v["excess"].median()
        ax.plot([x - 0.25, x + 0.25], [med, med], color=TEXT, lw=2)
        ax.annotate(f"median {med:+.0f}, {(v['excess'] > 0).sum()}/{len(v)} > 0",
                    (x + 0.27, med), fontsize=8, color=TEXT, va="center")
    out = db[(db["kind"] != "placebo") & (db["excess"] < -500)]
    for _, r in out.iterrows():
        x = 0 if r["kind"] == "quarterly" else 1
        ax.annotate(f"{r['trade_date']} (index range "
                    f"{rng_pct[r['trade_date']]:.1f}%)",
                    (x, r["excess"]), xytext=(10, 0), textcoords="offset points",
                    fontsize=7, color=TEXT2, va="center")
    ax.set_xticks([0, 1], ["Quarterly ex-dates\n(Mar/Jun/Sep/Dec)", "Other monthly\nex-dates"])
    ax.set_xlim(-0.5, 2.0)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Index points")
    ax.set_title("Front-leg residual on the last cum-dividend day, minus its "
                 "4-day median before", loc="left", fontsize=10, color=TEXT)
    fig.text(0.01, 0.01, "Residual = front-leg implied dividend − Nikkei booked "
             "over the same window. Bar = group median.", fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG / "day_before.png")
    plt.close(fig)


def fig_noise_by_range(byr: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    w = 0.36
    for j, (col, color, name) in enumerate((
            ("resid_front", FRONT, "Front leg (needs spot)"),
            ("resid_window", SPREAD, "Calendar spread (spot-free)"))):
        g = byr[byr["series"] == col].sort_values("range_quintile")
        xs = g["range_quintile"] + (j - 0.5) * (w + 0.03)
        bars = ax.bar(xs, g["robust_sd_change"], width=w, color=color, label=name)
        for b, v in zip(bars, g["robust_sd_change"]):
            ax.annotate(f"{v:.0f}", (b.get_x() + b.get_width() / 2, v),
                        xytext=(0, 2), textcoords="offset points",
                        ha="center", fontsize=7.5, color=TEXT)
    g = byr[byr["series"] == "resid_front"].sort_values("range_quintile")
    ax.set_xticks(g["range_quintile"],
                  [f"Q{q}\n{a:.1f}–{b:.1f}%" for q, a, b in
                   zip(g["range_quintile"], g["range_pct_lo"], g["range_pct_hi"])],
                  fontsize=7.5)
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("Quintile of Nikkei 225 intraday range (high − low) / close")
    ax.set_ylabel("Robust SD of daily change (pts)")
    ax.legend(loc="upper left", fontsize=8)
    ax.set_title("Day-to-day noise in implied dividends rises with the "
                 "day's volatility", loc="left", fontsize=10, color=TEXT)
    fig.text(0.01, 0.01, "Residuals net of Nikkei booked dividends; changes "
             "touching any ex-date or its eve excluded. Robust SD = 1.4826 × MAD.",
             fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG / "noise_by_range.png")
    plt.close(fig)


def main() -> int:
    FIG.mkdir(parents=True, exist_ok=True)
    ev = pd.read_csv(OUT / "event_study.csv")
    paths = pd.read_csv(OUT / "event_paths.csv")
    noise = pd.read_csv(OUT / "noise_summary.csv").set_index("series")
    fig_event_paths(ev, paths, float(noise.loc["resid_front", "noise_sd"]))
    fig_day_before(pd.read_csv(OUT / "day_before.csv"),
                   pd.read_csv(ROOT / "data" / "interim" / "nikkei225_daily.csv"))
    fig_noise_by_range(pd.read_csv(OUT / "noise_by_range.csv"))
    print(f"wrote 3 figures to {FIG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
