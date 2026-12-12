"""TONA (無担保コールO/N物レート（平均）, BoJ series FM01'STRDCLUCON).

The BoJ time-series API returns one JSON object with every calendar day in
the requested months; non-business days and days not yet published are null.
Rates are percent per annum, ACT/365 money-market convention.

Timing. The BoJ publishes the rate for value date d after the market on d
(preliminary, evening) and finalises it on the next business day (morning).
Nikkei 225 futures settle at the end of the day session (15:45 JST), before
either. So the level known when the settlement price of trade date t is set
is the rate for the last value date strictly before t: ``known_rate`` uses
that, never the rate of t itself.
"""
from __future__ import annotations

import bisect
import json
from datetime import date
from pathlib import Path

SERIES_CODE = "STRDCLUCON"
UNIT = "percent per annum"


def parse_boj_json(src: Path | bytes) -> list[dict]:
    """[{date, tona_pct}] for published days, in date order.

    Raises on a non-200 response, a paged (incomplete) response, another
    series, another unit, or dates that are not strictly increasing.
    """
    raw = src if isinstance(src, bytes) else Path(src).read_bytes()
    body = json.loads(raw)
    if body.get("STATUS") != 200:
        raise ValueError(f"BoJ API status {body.get('STATUS')}: {body.get('MESSAGE')}")
    if body.get("NEXTPOSITION"):
        raise ValueError(f"incomplete response, next position {body['NEXTPOSITION']}")
    (series,) = body["RESULTSET"]
    if series["SERIES_CODE"] != SERIES_CODE:
        raise ValueError(f"unexpected series {series['SERIES_CODE']}")
    if series["UNIT"] != UNIT:
        raise ValueError(f"unexpected unit {series['UNIT']}")

    values = series["VALUES"]
    dates, rates = values["SURVEY_DATES"], values["VALUES"]
    if len(dates) != len(rates):
        raise ValueError("dates and values differ in length")
    rows = []
    for d, v in zip(dates, rates):
        if v is None or v == "":
            continue
        s = str(d)
        rows.append({"date": date(int(s[:4]), int(s[4:6]), int(s[6:8])), "tona_pct": float(v)})
    for a, b in zip(rows, rows[1:]):
        if not a["date"] < b["date"]:
            raise ValueError(f"dates not increasing at {a['date']} -> {b['date']}")
    return rows


def known_rate(trade_dates, obs: list[dict], max_gap_days: int = 7) -> list[dict]:
    """For each trade date t, the TONA of the last value date strictly before t.

    Returns [{trade_date, rate_date, r}] with r a decimal (0.00477 for
    0.477%). Raises if there is no earlier observation or it is more than
    max_gap_days calendar days old (a hole in the download).
    """
    obs_dates = [o["date"] for o in obs]
    out = []
    for t in trade_dates:
        i = bisect.bisect_left(obs_dates, t) - 1
        if i < 0:
            raise ValueError(f"no TONA observation before {t}")
        o = obs[i]
        if (t - o["date"]).days > max_gap_days:
            raise ValueError(f"last TONA before {t} is {o['date']}")
        out.append({"trade_date": t, "rate_date": o["date"], "r": o["tona_pct"] / 100})
    return out


def realised_rate(obs: list[dict], a: date, b: date,
                  max_gap_days: int = 7) -> float:
    """Realised TONA compounded over [a, b), as a continuously compounded
    annual rate (ACT/365): ln(prod_i (1 + r_i n_i / 365)) / ((b - a) / 365).

    obs   [{date, tona_pct}] in date order (parse_boj_json output)
    r_i   rate of value date d_i, n_i calendar days from d_i to the next
          value date (or to b), so the rate of a Friday accrues 3 days.

    This is ex post: it uses rates published after the trade date. Returns
    NaN if the data do not cover [a, b) (first value date after a, last
    value date before the business day preceding b, or a hole of more than
    max_gap_days).
    """
    from src.calendar_jp import prev_bd  # local: tona has no other deps

    import math

    if not a < b:
        raise ValueError(f"empty period {a} .. {b}")
    dates = [o["date"] for o in obs]
    i = bisect.bisect_right(dates, a) - 1          # value date in force at a
    if i < 0 or (a - dates[i]).days > max_gap_days:
        return math.nan
    if dates[-1] < prev_bd(b):                     # last accrual day not published
        return math.nan
    log_growth = 0.0
    while i < len(obs) and dates[i] < b:
        start = max(dates[i], a)
        end = min(dates[i + 1], b) if i + 1 < len(obs) else b
        if (end - start).days > max_gap_days:
            return math.nan
        log_growth += math.log1p(obs[i]["tona_pct"] / 100 * (end - start).days / 365)
        i += 1
    return log_growth / ((b - a).days / 365)
