"""Unit tests for the Lending Club loader's data-cleaning functions (no database needed)."""
from datetime import date
from decimal import Decimal
from pathlib import Path

from scripts.load_lending_club import (
    add_months,
    build_payment_schedule,
    parse_lc_date,
    parse_rate,
    parse_term,
    read_loans,
)

SAMPLE_CSV = Path(__file__).resolve().parent.parent / "data" / "sample_loans.csv"


def test_parse_lc_date():
    assert parse_lc_date("Dec-2015") == date(2015, 12, 1)
    assert parse_lc_date(None) is None
    assert parse_lc_date(float("nan")) is None


def test_parse_term_and_rate():
    assert parse_term(" 36 months") == 36
    assert parse_rate(13.99) == Decimal("13.99")
    assert parse_rate("13.99%") == Decimal("13.99")


def test_add_months_rolls_over_the_year():
    assert add_months(date(2015, 12, 1), 1) == date(2016, 1, 1)
    assert add_months(date(2015, 12, 1), 25) == date(2018, 1, 1)


def test_schedule_adds_up_to_total_paid():
    schedule = build_payment_schedule(date(2015, 12, 1), Decimal("123.03"), Decimal("4421.72"), date(2019, 1, 1))
    assert sum(amount for _, amount in schedule) == Decimal("4421.72")
    assert schedule[0] == (date(2016, 1, 1), Decimal("123.03"))
    assert schedule[-1][0] == date(2019, 1, 1)  # final payment lands on the last payment date


def test_schedule_never_goes_past_last_payment_date():
    # paid off early: big final payment after only a few months
    schedule = build_payment_schedule(date(2015, 12, 1), Decimal("289.91"), Decimal("11740.50"), date(2016, 7, 1))
    assert len(schedule) == 7  # Jan..Jun 2016 regular payments + the payoff in Jul 2016
    assert all(pay_date <= date(2016, 7, 1) for pay_date, _ in schedule)
    assert [d for d, _ in schedule].count(date(2016, 7, 1)) == 1  # only ONE payment on the last date
    assert schedule[-1][1] == Decimal("10001.04")  # the big payoff
    assert sum(amount for _, amount in schedule) == Decimal("11740.50")


def test_schedule_with_no_last_payment_date():
    schedule = build_payment_schedule(date(2018, 1, 1), Decimal("100.00"), Decimal("250.00"), None)
    assert schedule == [(date(2018, 2, 1), Decimal("100.00")), (date(2018, 3, 1), Decimal("100.00")),
                        (date(2018, 4, 1), Decimal("50.00"))]


def test_schedule_is_empty_when_nothing_was_paid():
    assert build_payment_schedule(date(2018, 1, 1), Decimal("154.87"), Decimal("0.00"), None) == []


def test_read_loans_skips_summary_lines_and_respects_limit():
    loans = read_loans(SAMPLE_CSV, limit=100)
    assert len(loans) == 8  # the "Total amount funded..." line at the end is skipped
    assert loans[0]["loan_id"] == 900001
    assert loans[0]["term_months"] == 36
    assert len(read_loans(SAMPLE_CSV, limit=3)) == 3
