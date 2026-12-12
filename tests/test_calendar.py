"""Calendar tests.

Dates marked PUBLISHED come from JPX documents (daily report of 2025-01-10,
monthly quotation PDFs, the final-settlement-price page). The others test the
rules themselves.
"""
from datetime import date

from src.calendar_jp import (
    ex_date, front_quarterly_contracts, is_business_day,
    is_quarter_end_settlement_day, last_trading_day, record_date, sq_date,
)


def test_last_trading_days_published():
    assert last_trading_day(2025, 3) == date(2025, 3, 13)    # daily report 2025-01-10
    assert last_trading_day(2025, 12) == date(2025, 12, 11)  # monthly quotations
    assert last_trading_day(2026, 6) == date(2026, 6, 11)
    assert last_trading_day(2026, 12) == date(2026, 12, 10)


def test_sq_dates_published():
    assert sq_date(2026, 6) == date(2026, 6, 12)
    assert sq_date(2026, 7) == date(2026, 7, 10)
    assert sq_date(2026, 8) == date(2026, 8, 14)


def test_sq_moves_back_when_second_friday_is_holiday():
    # 2022-02-11 (2nd Friday) was National Foundation Day.
    assert sq_date(2022, 2) == date(2022, 2, 10)


def test_exchange_closed_days():
    assert not is_business_day(date(2025, 12, 31))
    assert not is_business_day(date(2026, 1, 2))
    assert not is_business_day(date(2026, 9, 22))  # sandwiched holiday
    assert is_business_day(date(2026, 1, 5))


def test_record_and_ex_dates():
    assert record_date(2025, 3) == date(2025, 3, 31)
    assert ex_date(2025, 3) == date(2025, 3, 28)    # Monday record -> Friday ex
    assert ex_date(2024, 3) == date(2024, 3, 28)
    assert ex_date(2024, 9) == date(2024, 9, 27)
    assert ex_date(2025, 9) == date(2025, 9, 29)


def test_quarter_end_flag():
    assert is_quarter_end_settlement_day(date(2025, 3, 31))
    assert not is_quarter_end_settlement_day(date(2025, 3, 28))
    assert not is_quarter_end_settlement_day(date(2025, 4, 30))


def test_front_contracts_roll_after_ltd():
    assert front_quarterly_contracts(date(2025, 3, 13)) == [(2025, 3), (2025, 6)]
    assert front_quarterly_contracts(date(2025, 3, 14)) == [(2025, 6), (2025, 9)]
    assert front_quarterly_contracts(date(2025, 1, 10)) == [(2025, 3), (2025, 6)]
