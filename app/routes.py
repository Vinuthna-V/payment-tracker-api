"""The API endpoints: a health check plus the two payment endpoints."""
from decimal import Decimal

from flask import Blueprint, jsonify, request

from .db import get_db
from .validation import ValidationError, validate_payment

bp = Blueprint("payments", __name__)

# Loans in these states are finished, so new payments are rejected.
CLOSED_STATUSES = {"Fully Paid", "Charged Off"}


@bp.get("/health")
def health():
    """Liveness check: answers whenever the app is running. It does not touch the database."""
    return jsonify(status="ok"), 200


@bp.post("/payments")
def record_payment():
    """Endpoint 1: record a payment on a loan."""
    payload = request.get_json(silent=True)  # None if the body is not valid JSON
    try:
        data = validate_payment(payload)
    except ValidationError as exc:
        return jsonify(error="Invalid request", details=exc.errors), 400

    conn = get_db()
    with conn.cursor() as cur:
        # %s placeholders = parameterized query. psycopg2 fills in the values safely,
        # which prevents SQL injection. Never build SQL with f-strings from user input.
        cur.execute("SELECT loan_id, loan_status FROM loans WHERE loan_id = %s", (data["loan_id"],))
        loan = cur.fetchone()
        if loan is None:
            return jsonify(error=f"Loan {data['loan_id']} not found"), 404
        if loan["loan_status"] in CLOSED_STATUSES:
            return jsonify(error=f"Loan {data['loan_id']} is closed ({loan['loan_status']}) and cannot accept payments"), 409

        cur.execute(
            """
            INSERT INTO payments (loan_id, amount, payment_date)
            VALUES (%s, %s, %s)
            RETURNING payment_id, loan_id, amount, payment_date
            """,
            (data["loan_id"], data["amount"], data["payment_date"]),
        )
        payment = cur.fetchone()
    conn.commit()

    return jsonify(
        payment_id=payment["payment_id"],
        loan_id=payment["loan_id"],
        amount=str(payment["amount"]),
        payment_date=payment["payment_date"].isoformat(),
    ), 201


# One query joins all three tables. LEFT JOIN keeps the user row even when the user
# has no loans or payments, so we can tell "user not found" (0 rows) from "no payments yet".
PAYMENT_HISTORY_SQL = """
    SELECT u.user_id,
           l.loan_id,
           l.grade,
           l.loan_status,
           p.payment_id,
           p.amount,
           p.payment_date
    FROM users u
    LEFT JOIN loans l    ON l.user_id = u.user_id
    LEFT JOIN payments p ON p.loan_id = l.loan_id
    WHERE u.user_id = %s
    ORDER BY p.payment_date DESC NULLS LAST, p.payment_id DESC
"""


@bp.get("/users/<int:user_id>/payments")
def payment_history(user_id):
    """Endpoint 2: get a user's payment history across all their loans."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(PAYMENT_HISTORY_SQL, (user_id,))
        rows = cur.fetchall()

    if not rows:
        return jsonify(error=f"User {user_id} not found"), 404

    payments = [
        {
            "payment_id": r["payment_id"],
            "loan_id": r["loan_id"],
            "amount": str(r["amount"]),
            "payment_date": r["payment_date"].isoformat(),
            "loan_grade": r["grade"],
            "loan_status": r["loan_status"],
        }
        for r in rows
        if r["payment_id"] is not None
    ]
    total = sum((Decimal(p["amount"]) for p in payments), Decimal("0.00"))

    return jsonify(user_id=user_id, payment_count=len(payments), total_paid=str(total), payments=payments), 200
