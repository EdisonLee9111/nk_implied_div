"""TONA parser and no-look-ahead rule, on values copied from the BoJ
response for 2024-12-01 .. 2024-12-09."""
import json
from datetime import date

import pytest

from src.tona import known_rate, parse_boj_json


def body(**over):
    series = {"SERIES_CODE": "STRDCLUCON", "UNIT": "percent per annum",
              "VALUES": {"SURVEY_DATES": [20241201, 20241202, 20241203, 20241204, 20241205,
                                          20241206, 20241207, 20241208, 20241209],
                         "VALUES": [None, 0.227, 0.227, 0.227, 0.232, 0.227, None, None, 0.227]}}
    series.update(over.pop("series", {}))
    b = {"STATUS": 200, "MESSAGE": "Successfully completed", "NEXTPOSITION": None,
         "RESULTSET": [series]}
    b.update(over)
    return json.dumps(b).encode()


def test_parse_skips_nulls():
    rows = parse_boj_json(body())
    assert [r["date"] for r in rows][:2] == [date(2024, 12, 2), date(2024, 12, 3)]
    assert len(rows) == 6
    assert rows[3] == {"date": date(2024, 12, 5), "tona_pct": 0.232}


@pytest.mark.parametrize("over, msg", [
    ({"STATUS": 400}, "status"),
    ({"NEXTPOSITION": 501}, "incomplete"),
    ({"series": {"SERIES_CODE": "STRDCLUCOT"}}, "series"),
    ({"series": {"UNIT": "percent"}}, "unit"),
])
def test_parse_rejects(over, msg):
    with pytest.raises(ValueError, match=msg):
        parse_boj_json(body(**over))


def test_known_rate_uses_previous_value_date():
    obs = parse_boj_json(body())
    out = known_rate([date(2024, 12, 6), date(2024, 12, 9)], obs)
    # Fri 6 Dec: Thu 5 Dec's 0.232%, not its own 0.227%
    assert out[0] == {"trade_date": date(2024, 12, 6), "rate_date": date(2024, 12, 5),
                      "r": pytest.approx(0.00232)}
    # Mon 9 Dec: across the weekend to Fri 6 Dec
    assert out[1]["rate_date"] == date(2024, 12, 6)


def test_known_rate_rejects_holes():
    obs = parse_boj_json(body())
    with pytest.raises(ValueError, match="no TONA"):
        known_rate([date(2024, 12, 2)], obs)
    with pytest.raises(ValueError, match="last TONA"):
        known_rate([date(2024, 12, 20)], obs)


def test_realised_rate_compounds_weekend_days():
    import math
    from src.tona import realised_rate
    obs = parse_boj_json(body())
    # [2024-12-05, 2024-12-09): Thu 0.232 (1 day), Fri 0.227 (3 days)
    r = realised_rate(obs, date(2024, 12, 5), date(2024, 12, 9))
    growth = (1 + 0.00232 / 365) * (1 + 0.00227 * 3 / 365)
    assert r == pytest.approx(math.log(growth) / (4 / 365))


def test_realised_rate_flat_equals_level():
    import math
    from src.tona import realised_rate
    obs = [{"date": date(2025, 1, d), "tona_pct": 0.5} for d in (6, 7, 8, 9, 10)]
    r = realised_rate(obs, date(2025, 1, 7), date(2025, 1, 10))
    assert r == pytest.approx(365 * math.log1p(0.005 / 365), rel=1e-12)


def test_realised_rate_nan_when_not_covered():
    import math
    from src.tona import realised_rate
    obs = parse_boj_json(body())
    assert math.isnan(realised_rate(obs, date(2024, 12, 5), date(2024, 12, 20)))
    assert math.isnan(realised_rate(obs, date(2024, 11, 1), date(2024, 12, 5)))
