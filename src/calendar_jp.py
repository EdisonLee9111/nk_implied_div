"""Japanese cash-market calendar and the dates that matter for index futures.

Conventions (each one is a modelling choice you should be able to defend):

* Business day = TSE cash-market trading day: Mon-Fri, not a national holiday
  (jpholiday, incl. substitute and "sandwiched" holidays), and not Dec 31,
  Jan 1, Jan 2, Jan 3.
  OSE has traded derivatives on some national holidays since Sep 2022
  ("holiday trading"). Those futures rows have no matching index close, so
  the pipeline drops them; they are NOT business days here.

* SQ date of contract month (y, m) = second Friday of that month; if that is
  not a business day, the previous business day. The SQ value is computed
  from the opening prices of constituents on that day.

* Last trading day (LTD) = business day before the SQ date.

* Dividend record date (kenri kakutei-bi) for month m = last business day of
  month m. With T+2 settlement (since July 2019) the last cum-dividend day is
  two business days before the record date, so the EX-DATE is ONE business
  day before the record date.

* Quarter-end settlement day = last business day of Mar/Jun/Sep/Dec. On that
  day JSCC sets every index-futures settlement price to its own theoretical
  price, so implied dividends from that day are circular and are excluded.
  Note it is the day right AFTER the March/September ex-date.
"""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

import jpholiday

QUARTERLY_MONTHS = (3, 6, 9, 12)
_EXCHANGE_CLOSED_MD = {(12, 31), (1, 1), (1, 2), (1, 3)}


@lru_cache(maxsize=None)
def is_business_day(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    if (d.month, d.day) in _EXCHANGE_CLOSED_MD:
        return False
    return not jpholiday.is_holiday(d)


def prev_bd(d: date) -> date:
    """Business day strictly before d."""
    d -= timedelta(days=1)
    while not is_business_day(d):
        d -= timedelta(days=1)
    return d


def next_bd(d: date) -> date:
    """Business day strictly after d."""
    d += timedelta(days=1)
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def business_days(start: date, end: date) -> list[date]:
    """All business days in [start, end]."""
    out, d = [], start
    while d <= end:
        if is_business_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def second_friday(y: int, m: int) -> date:
    first = date(y, m, 1)
    offset = (4 - first.weekday()) % 7  # Friday = 4
    return first + timedelta(days=offset + 7)


def sq_date(y: int, m: int) -> date:
    d = second_friday(y, m)
    while not is_business_day(d):
        d -= timedelta(days=1)
    return d


def last_trading_day(y: int, m: int) -> date:
    return prev_bd(sq_date(y, m))


def last_bd_of_month(y: int, m: int) -> date:
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return prev_bd(nxt)


def record_date(y: int, m: int) -> date:
    return last_bd_of_month(y, m)


def ex_date(y: int, m: int) -> date:
    return prev_bd(record_date(y, m))


def is_quarter_end_settlement_day(d: date) -> bool:
    return d.month in QUARTERLY_MONTHS and d == last_bd_of_month(d.year, d.month)


def front_quarterly_contracts(t: date, n: int = 2) -> list[tuple[int, int]]:
    """The n nearest quarterly contract months still trading on date t.

    A contract is still trading on its own LTD, so on the LTD it is the front.
    """
    out: list[tuple[int, int]] = []
    y, m = t.year, t.month
    while len(out) < n:
        if m in QUARTERLY_MONTHS and last_trading_day(y, m) >= t:
            out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def year_frac(t: date, T: date) -> float:
    """ACT/365 year fraction from t to T."""
    return (T - t).days / 365.0
