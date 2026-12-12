"""Parser tests on lines copied from the Nikkei CSVs: expected dividend
(2023-01-04 .. 2023-01-05, where the 2023 index starts beside 2022) and
Nikkei 225 OHLC (2026-12-09 .. 2026-12-10)."""
from datetime import date

import pytest

from src.nikkei_div import parse_close_csv, parse_index_csv

FOOTER = ('"本資料は日経の著作物であり、本資料の全部又は一部を、いかなる形式によっても'
          '日経に無断で複写、複製、転載または流布することができません。"')
SAMPLE = ("データ日付,終値,年\r\n"
          '"2023/01/04","599.63","2022"\r\n'
          '"2023/01/05","599.63","2022"\r\n'
          '"2023/01/05","0.00","2023"\r\n'
          + FOOTER + "\r\n")


def test_parse_rows_and_skip_footer():
    rows = parse_index_csv(SAMPLE.encode("cp932"))
    assert rows == [
        {"date": date(2023, 1, 4), "year": 2022, "close": 599.63},
        {"date": date(2023, 1, 5), "year": 2022, "close": 599.63},
        {"date": date(2023, 1, 5), "year": 2023, "close": 0.0},
    ]


def test_duplicate_date_year_rejected():
    dup = SAMPLE.replace('"2023/01/05","0.00","2023"', '"2023/01/05","0.00","2022"')
    with pytest.raises(ValueError, match="duplicate"):
        parse_index_csv(dup.encode("cp932"))


def test_unexpected_header_rejected():
    with pytest.raises(ValueError, match="header"):
        parse_index_csv(SAMPLE.replace("終値", "始値").encode("cp932"))


CLOSE_SAMPLE = ("データ日付,終値,始値,高値,安値\r\n"
                '"2026/12/09","59354.99","59556.19","59657.64","59111.52"\r\n'
                '"2026/12/10","59814.04","59722.32","60446.61","59214.55"\r\n'
                + FOOTER + "\r\n")


def test_parse_close_rows():
    rows = parse_close_csv(CLOSE_SAMPLE.encode("cp932"))
    assert rows[1] == {"date": date(2026, 12, 10), "open": 59_722.32, "high": 60_446.61,
                       "low": 59_214.55, "close": 59_814.04}
    assert len(rows) == 2


def test_close_file_is_not_an_index_file():
    with pytest.raises(ValueError, match="header"):
        parse_index_csv(CLOSE_SAMPLE.encode("cp932"))
