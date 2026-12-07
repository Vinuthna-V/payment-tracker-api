"""Unit tests for the payment validation logic (no database needed)."""
from datetime import date
from decimal import Decimal

import pytest

from app.validation import ValidationError, validate_payment

TODAY = date(2026, 1, 15)


def errors_for(payload):
    with pytest.raises(ValidationError) as exc_info:
        validate_payment(payload, today=TODAY)
    return exc_info.value.errors


def test_valid_payment_returns_clean_values():
    result = validate_payment({"loan_id": 1001, "amount": 250.5, "payment_date": "2026-01-10"}, today=TODAY)
    assert result == {"loan_id": 1001, "amount": Decimal("250.50"), "payment_date": date(2026, 1, 10)}


def test_payment_date_defaults_to_today():
    result = validate_payment({"loan_id": 1, "amount": 10}, today=TODAY)
    assert result["payment_date"] == TODAY


def test_amount_as_string_is_accepted():
    assert validate_payment({"loan_id": 1, "amount": "99.99"}, today=TODAY)["amount"] == Decimal("99.99")


@pytest.mark.parametrize("body", [None, [], "hello", 42])
def test_body_must_be_an_object(body):
    assert "body" in errors_for(body)


def test_missing_fields_are_reported_together():
    errors = errors_for({})
    assert set(errors) == {"loan_id", "amount"}


@pytest.mark.parametrize("loan_id", [0, -5, "1001", 10.5, True])
def test_bad_loan_id(loan_id):
    assert "loan_id" in errors_for({"loan_id": loan_id, "amount": 10})


@pytest.mark.parametrize("amount, message_part", [
    (0, "greater than 0"),
    (-20, "greater than 0"),
    ("abc", "must be a number"),
    ("NaN", "must be a number"),
    (True, "must be a number"),
    (10.555, "2 decimal places"),
    (2_000_000, "cannot be more than"),
])
def test_bad_amount(amount, message_part):
    assert message_part in errors_for({"loan_id": 1, "amount": amount})["amount"]


@pytest.mark.parametrize("payment_date", ["2026-13-01", "15/01/2026", "yesterday", 20260115])
def test_bad_payment_date_format(payment_date):
    assert "payment_date" in errors_for({"loan_id": 1, "amount": 10, "payment_date": payment_date})


def test_future_payment_date_is_rejected():
    errors = errors_for({"loan_id": 1, "amount": 10, "payment_date": "2026-01-16"})
    assert "future" in errors["payment_date"]
