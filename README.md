# Nikkei 225 implied dividends from futures

**Status: v1.** 451 OSE trading days, 2025-02-03 .. 2026-12-09.

* **What:** this project backs out the dividends priced into Nikkei 225 futures calendar spreads, ex-date window by window. It compares them with the dividends Nikkei booked and with Nikkei 225 Dividend Index futures.
* **Finding:** index futures price every completed window 29–113 points below Nikkei's booked dividends, which is 31–71 bp a year as a financing basis over TONA. Dividend futures land within ±10 points of the booked amount in 5 of 6 windows. So the shortfall is mostly financing basis and tax, not lower expected dividends.
* **Limit:** the spot-based front leg carries about 126 points of timing noise, against about 50 for the spread. It cannot resolve a single ex-date's dividend.

![Dividends by ex-date window: index-futures spread vs dividend futures vs Nikkei booked](output/figures/window_vs_booked.png)

This uses free public data only. Every number in `output/` comes from the
downloads listed under [Data to download](#data-to-download-free). The
Nikkei files are not redistributed here (see that section), and the tests
need none of the data.

## Key modelling decisions

| Decision | Choice | Why |
|---|---|---|
| Contracts | Nikkei 225 Large, nearest **two** quarterly months | JSCC sets settlement of the 3rd and later months to its own theoretical price `S·e^{(r−δ)T}` with a JSCC-chosen dividend yield δ, so dividends implied from them are circular |
| Excluded days | Last business day of Mar/Jun/Sep/Dec | All contracts settle at the JSCC theoretical price that day |
| Price | Daily settlement price | Last outright trade from 15:30 to the end of the day session (before 2024-11-05: from 15:00) |
| Main measure | Calendar-spread dividend `F1·e^{f(T2−T1)} − F2` | Spot cancels, so the 15-minute gap between the index close and the futures settlement does not enter |
| Secondary measure | Front leg `S·e^{rT} − F1` | Needs spot; carries the timing-mismatch noise, which is measured, not assumed |
| What is recovered | Dividends carried **forward** to SQ (FV), not PV | `F = (S − PV(D))·e^{rT}` ⇒ `S·e^{rT} − F = PV(D)·e^{rT}` |
| Rate | TONA (BoJ) level known on date t, flat | No look-ahead. Robustness: realised TONA compounded over [t, T1) and [T1, T2), ex post (`*_real` columns) |
| Year fraction | ACT/365, trade date → SQ date | T+2 spot settlement refinement left as a parameter (~±3 pts) |
| SQ date | 2nd Friday, previous business day if closed | Exchange rule; tested against published dates |
| Ex-date | Business day before the month-end record date | T+2 settlement since July 2019 |
| Benchmark (ex ante) | Jump in the Nikkei 225 Expected Dividend Index on ex-dates | Nikkei books its forecast dividend on the ex-date |
| Benchmark (final) | Later adjustments of that index; Nikkei 225 Dividend Index | Year-end dividends confirm at the AGM, interim at the earnings release |
| Benchmark (market) | OSE Nikkei 225 Dividend Index futures, same trade days as the spread | Prices gross dividends with no financing leg, so `spread − DF` is financing basis + tax and `DF − booked` is the market's forecast error |
| DF → window | `Σ_y booked_{W,y} · (DF_y − E_y(t)) / (final_y − E_y(t))` | DF is an annual total; the window gets Nikkei's ex-post split, scaled by the market's relative error on the rest of year y (`E_y(t)`: Expected Dividend Index on t). Exact, no scaling, for a December part priced in late Nov/Dec |
| Year total not yet final | Last DF settlement in the data (2026: 990, 2026-12-09), flagged `df_final_proxy` | Dividend Index not final until April; ±10 points on it move the 2026 windows by ≤ 3.5 points |

The futures give a **net** number: dividends (after the marginal arbitrageur's
tax) minus the financing basis over TONA (stock-borrow fee, funding spread,
balance-sheet cost). `src/implied.py` documents the algebra, including the
exact inversion for that basis.

## Data to download (free)

Put every file in `data/raw/` unchanged.

What is in the repository:
* **Nikkei data is not included.** That covers the raw CSVs in items 2–3
  and their parsed copies, `data/interim/nikkei225_daily.csv` and
  `nikkei_dividend_indices.csv`. Nikkei's terms of use limit the data to
  personal or internal use and forbid giving it to third parties, so
  download it yourself. The free window is the last 3 years of daily data,
  and this sample starts on 2025-02-03, so it is still covered. The Nikkei
  Stock Average (Nikkei 225), the Nikkei 225 Dividend Index and the Nikkei
  225 Expected Dividend Index are the intellectual property of Nikkei Inc.,
  which owns their copyrights.
* **The OSE daily reports are not included** either, because of their size
  (`.gitignore`).
* **The TONA response is included** (`data/raw/tona/`). Source: Bank of
  Japan. This project uses the API provided by the "Bank of Japan
  Time-Series Data Search." The Bank of Japan does not guarantee the
  content of this project.

1. **OSE daily reports** (per-contract settlement prices for Nikkei 225,
   mini, TOPIX and Nikkei 225 Dividend Index futures):
   ```
   python scripts/fetch_ose_daily.py --dry-run          # coverage only
   python scripts/fetch_ose_daily.py --start 2025-02-01 --end 2026-12-08
   ```
   Free back numbers start in 2025-02 (`*_OSE_ALL.pdf` up to 2026-01,
   `Daily_Report_OSE_*.zip` after). Then parse them:
   ```
   python scripts/build_settlements.py
   ```
   → `data/interim/ose_settlements.csv` (settlement, volume, open interest
   for Nikkei 225 Large, mini, TOPIX and Nikkei 225 Dividend Index futures)
   and `data/interim/ose_reference_index.csv` (Nikkei 225 / TOPIX OHLC
   printed in the report).
2. **Nikkei 225 daily close**: indexes.nikkei.co.jp → ダウンロードセンター →
   日経平均株価 → 日次データ (3 years free). The OSE report already prints the
   Nikkei 225 close; this file (`nikkei_stock_average_daily_jp.csv`) is the
   independent cross-check, parsed together with item 3.
3. **Nikkei 225 Expected Dividend Index and Nikkei 225 Dividend Index**, daily:
   same download centre, 配当関連指数シリーズ → 日次データ
   (`nikkei_stock_average_edp_daily_jp.csv`, `nikkei_stock_average_dp_daily_jp.csv`).
   Then parse them:
   ```
   python scripts/build_nikkei_div.py
   ```
   → `data/interim/nikkei_dividend_indices.csv` (date, index, year, close;
   `year` is the calendar year of ex-dates the value accumulates) and
   `data/interim/nikkei225_daily.csv` (OHLC). The script compares the latter
   with `ose_reference_index.csv` and fails on any difference > 0.005.
4. **TONA** (無担保コールO/N物レート（平均）) from the BoJ API:
   ```
   python scripts/fetch_tona.py --start 2024-12 --end 2026-12
   python scripts/build_tona.py
   ```
   → `data/interim/tona.csv` (value date, percent as published) and
   `data/interim/tona_known.csv` (per OSE trade date: the rate of the
   previous value date, decimal). The BoJ publishes the rate for day d only
   after the futures close on d, so the rate of t itself is never used on t.
   The script fails if an OSE trade date has no TONA value.

5. **Implied-dividend panel**:
   ```
   python scripts/build_panel.py
   ```
   → `output/implied_panel.csv` (per trade date: contracts, SQ dates, year
   fractions, settlements, volume/OI, front-leg and spread dividends, rate
   sensitivity, and the dividends Nikkei booked in the Expected Dividend
   Index over the same ex-date windows) and `output/window_summary.csv`
   (per window: median and quartiles of the spread dividend over its last 20
   usable days, booked benchmark, gap, and the financing basis over TONA
   that would explain the gap; plus the dividend-futures window price over
   the same days, `gap_vs_df = spread − DF`, `df_vs_booked = DF − booked`
   (the two add up to `gap`), and `implied_basis_df_bp`; every spread
   column again with realised TONA: `fwd_real`, `div_window_real_*`,
   `gap_real`, `gap_vs_df_real`, `implied_basis_real_bp`,
   `implied_basis_df_real_bp`; NaN until TONA covers the window) and
   `output/div_futures_annual.csv` (per trade date and contract year:
   dividend-futures settlement, Expected Dividend Index so far, final
   total). `src/div_futures.py` has the algebra. The two contracts' settlements are last
   trades at different moments, so single-day spread values are noisy (tens
   of points, occasionally hundreds); use medians. Then
   ```
   python scripts/plot_panel.py
   ```
   → `output/figures/window_vs_booked.png`, `spread_daily.png`,
   `implied_basis.png`, `div_futures_annual.png` (numbers behind them:
   `window_summary.csv`, `div_futures_annual.csv`).

6. **Ex-date event study and timing noise** (`src/events.py` has the
   algebra):
   ```
   python scripts/build_events.py
   python scripts/plot_events.py
   ```
   → `output/event_study.csv`, `event_paths.csv`, `day_before.csv`,
   `noise_summary.csv`, `noise_by_range.csv`, `noise_gap.csv`, and
   `output/figures/event_paths.png`, `day_before.png`, `noise_by_range.png`.

## Results so far (2025-02 .. 2026-12)

* The spread-implied dividend is below Nikkei's booked dividends in every
  completed window, by 29–113 points; as a financing basis over TONA that is
  31–71 bp a year.
* Dividend futures put the same windows within ±10 points of Nikkei's
  booked amount in 5 of 6 completed windows (−3, +2, +4, −2, −30, −10);
  the exception is 2026-03→06, priced before the March 2026 dividends came
  in above expectations. So the spread's shortfall is almost all
  financing basis and tax, not the market expecting lower dividends:
  `spread − DF` is −26, −31, −44, −69, −15, −104 points, i.e. 27, 33, 41,
  56, 10, 64 bp a year over the known TONA (vs 31–71 bp against Nikkei);
  see the next point for how much of that is the rate.
* Rates: the BoJ raised TONA inside two windows (2025-12→2026-03: realised
  70 bp vs 48 bp known; 2026-06→09: 96 vs 73). With the realised rate the
  spread dividend there rises by 28 and 39 points, and the basis falls from
  57 / 71 to 35 / 46 bp against Nikkei, from 56 / 64 to 33 / 40 bp against
  the dividend futures; elsewhere it moves < 1 bp. With realised TONA the
  basis against the dividend futures is 28–42 bp in five of six windows,
  10 bp in 2026-03→06 (spread median inside the wide IQR 305–347). So
  about a third of the apparent basis in the hike windows was the flat-rate
  assumption. Realised TONA is perfect foresight: the forward curve on the
  day lies somewhere between the two, and a term premium is not captured.
* Caveat on the dividend futures: auction volume is near zero (trading is
  on J-NET, which the parser skips), and the settlement is unchanged on
  69% of days for the 2026 contract (81% for 2025). Near expiry it sits a
  few points above the final value (2024: 696 vs 692.00; 2025: 804 vs
  801.12). Treat single-day values as stale quotes; use medians.
* Timing noise: the residuals' daily changes have lag-1 autocorrelation
  −0.55 (front leg) and −0.51 (spread), close to the −0.5 of pure i.i.d.
  noise. Implied noise SD ≈ 126 points for the front leg and ≈ 50 for the
  spread; the front leg's grows from 65 to 216 points (robust SD of
  changes) from the calmest to the most volatile fifth of days. The front
  leg's deviation from its local median predicts the next day's opening gap
  with the expected negative sign (slope −0.39, t −2.3): part of the noise
  is the futures' move after the 15:30 cash close.
* Ex-date event study: with that noise, a single ex-date's "market minus
  Nikkei" (5-day medians either side) has SE ≈ 100 points; the seven
  quarterly estimates range from −133 to +173 and average about 0. The
  front leg cannot resolve one ex-date's dividend.
* On the last cum-dividend day of every quarterly ex-date (7/7) the front-
  leg residual sits above its preceding 4-day median (median +91 points);
  other monthly ex-dates show no such effect (6/15 positive) and all days
  are 53% positive. Seven events; cause not yet tested.

## Layout

```
src/calendar_jp.py   business days, SQ, LTD, ex-dates, quarter-end flag
src/implied.py       FV/PV implied dividend, window dividend, rate
                     sensitivity, implied financing spread
src/ose_report.py    parse settlement rows out of OSE daily-report PDFs
src/nikkei_div.py    parse Nikkei's dividend-index and Nikkei 225 CSVs
src/tona.py          parse the BoJ TONA response; rate known on a trade date
src/panel.py         daily panel: contract choice, implied dividends,
                     Expected-Dividend-Index benchmark per ex-date window
src/events.py        ex-date event study, timing-noise estimators
src/div_futures.py   dividend-index futures: annual price → window price
scripts/             fetch_ose_daily.py, fetch_tona.py, build_settlements.py,
                     build_nikkei_div.py, build_tona.py, build_panel.py, plot_panel.py,
                     build_events.py, plot_events.py
tests/               published-date checks, algebra identities, parser
data/raw/            original downloads, never modified (only TONA is
                     committed; see "Data to download")
output/              figures and tables
```

## Run

```
pip install pandas numpy matplotlib jpholiday pdfplumber pytest
python -m pytest -q
```
