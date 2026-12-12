"""Parser tests on page text copied from real reports (2026-09-04 sif_dyr,
2025-12-26 OSE_ALL). "?" stands in for the mojibake dash."""
from datetime import date

from src.ose_report import last_trading_date, parse_page

AUCTION_PAGE = """\
??225?? ??Price for Nikkei 225 Futures
Nikkei225Futures 2026?N9??4??(?j?)
????? AuctionMarket Friday,September4,2026
Volume Value Price Interest
202609 09.10 161090018 64,220 64,710 63,710 64,660 64,660 65,210 64,300 65,020 + 790 31,955 2,967 2,066,777 192,391 65,020.00 149,237
202709 09.09 162090018 ? ? ? ? ? ? ? ? ? ? ? ? ? 65,230.00 6
202706 06.10 162060018 ? ? ? ? ? ? ? ? ? ? ? ? ? 64,960.00 ?
?Q?l ???o???? Nikkei 225 64,498.94 65,182.45 64,228.47 65,020.94 + 806.46
Copyright(c) OsakaExchange,Inc.AllRightsReserved.
"""

JNET_PAGE = """\
Nikkei225Futures
J-NET?? J-NETMarket 2025?N12??26??(?j?)
????? TradeExchangedIssues Friday,December26,2025
202603 03.12 161030018 50,520.0000 50,962.5000 50,470.0000 50,900.0000 3,159 160,372
"""

SUMMARY_PAGE = """\
Total Total
Auction Market J-NET Market Auction Market J-NET Market
"""


def test_auction_page_rows():
    product, rows, ref = parse_page(AUCTION_PAGE)
    assert product == "Nikkei225Futures"
    assert len(rows) == 3
    front = rows[0]
    assert front["contract_month"] == "202609"
    assert front["last_trading_day"] == date(2026, 9, 10)
    assert front["settlement"] == 65_020.0
    assert front["volume"] == 31_955
    assert front["open_interest"] == 149_237
    assert rows[1]["volume"] is None and rows[1]["settlement"] == 65_230.0
    assert rows[2]["open_interest"] is None
    assert ref == {"index": "Nikkei 225", "open": 64_498.94, "high": 65_182.45,
                   "low": 64_228.47, "close": 65_020.94}


def test_jnet_and_summary_pages_ignored():
    assert parse_page(JNET_PAGE) == (None, [], None)
    assert parse_page(SUMMARY_PAGE) == (None, [], None)


def test_dividend_futures_ltd_is_next_march():
    assert last_trading_date("202612", "03", "31") == date(2027, 3, 31)
    assert last_trading_date("202609", "09", "10") == date(2026, 9, 10)
