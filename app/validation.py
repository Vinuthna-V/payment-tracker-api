"""Input validation for recording a payment.

These functions do not touch the database or Flask, so they are easy to unit test.
"""
from datetime import date
from decimal import Decimal, InvalidOperation

MAX_PAYMENT = Decimal("1000000.00")


class ValidationError(Exception):
    """Raised when the request body is invalid. `errors` maps field name -> message."""

    def __init__(self, errors):
        super().__init__("Invalid request")
        self.errors = errors


def validate_payment(payload, today=None):
    """Check a 'record payment' request body and return clean values.

    Expected body: {"loan_id": 123, "amount": 250.00, "payment_date": "2026-01-15"}
    payment_date is optional and defaults to today.
    """
    today = today or date.today()

    if not isinstance(payload, dict):
        raise ValidationError({"body": "Request body must be a JSON object."})

    errors = {}

    # loan_id: required positive whole number (True/False are not accepted as numbers)
    loan_id = payload.get("loan_id")
    if loan_id is None:
        errors["loan_id"] = "loan_id is required."
    elif isinstance(loan_id, bool) or not isinstance(loan_id, int) or loan_id <= 0:
        errors["loan_id"] = "loan_id must be a positive integer."

    # amount: required, greater than 0, at most 2 decimal places
    amount = None
    raw_amount = payload.get("amount")
    if raw_amount is None:
        errors["amount"] = "amount is required."
    elif isinstance(raw_amount, bool) or not isinstance(raw_amount, (int, float, str)):
        errors["amount"] = "amount must be a number."
    else:
        try:
            # str() first so 0.1 becomes Decimal('0.1'), not 0.1000000000000000055...
            amount = Decimal(str(raw_amount).strip())
        except InvalidOperation:
            errors["amount"] = "amount must be a number."
        else:
            if not amount.is_finite():
                errors["amount"] = "amount must be a number."
            elif amount <= 0:
                errors["amount"] = "amount must be greater than 0."
            elif amount > MAX_PAYMENT:
                errors["amount"] = f"amount cannot be more than {MAX_PAYMENT}."
            elif amount.as_tuple().exponent < -2:
                errors["amount"] = "amount can have at most 2 decimal places."

    # payment_date: optional, YYYY-MM-DD, not in the future
    payment_date = today
    raw_date = payload.get("payment_date")
    if raw_date is not None:
        if not isinstance(raw_date, str):
            errors["payment_date"] = "payment_date must be a string in YYYY-MM-DD format."
        else:
            try:
                payment_date = date.fromisoformat(raw_date)
            except ValueError:
                errors["payment_date"] = "payment_date must be a valid date in YYYY-MM-DD format."
            else:
                if payment_date > today:
                    errors["payment_date"] = "payment_date cannot be in the future."

    if errors:
        raise ValidationError(errors)

    return {"loan_id": loan_id, "amount": amount.quantize(Decimal("0.01")), "payment_date": payment_date}
