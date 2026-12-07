"""Tests for the two endpoints, run against a real PostgreSQL test database."""
from datetime import timedelta

import psycopg2


# ---------- POST /payments ----------

def test_record_payment_success(client):
    response = client.post("/payments", json={"loan_id": 1001, "amount": 123.03, "payment_date": "2025-04-01"})
    assert response.status_code == 201
    body = response.get_json()
    assert body["loan_id"] == 1001
    assert body["amount"] == "123.03"
    assert body["payment_date"] == "2025-04-01"
    assert isinstance(body["payment_id"], int)


def test_recorded_payment_is_saved_in_the_database(client, seeded_db):
    client.post("/payments", json={"loan_id": 2001, "amount": "194.70", "payment_date": "2025-07-01"})
    with psycopg2.connect(seeded_db) as conn, conn.cursor() as cur:
        cur.execute("SELECT amount::text, payment_date::text FROM payments WHERE loan_id = 2001")
        assert cur.fetchall() == [("194.70", "2025-07-01")]


def test_payment_date_defaults_to_today(client, today):
    response = client.post("/payments", json={"loan_id": 1001, "amount": 50})
    assert response.get_json()["payment_date"] == today.isoformat()


def test_invalid_body_returns_400_with_details(client):
    response = client.post("/payments", json={"loan_id": "abc", "amount": -5})
    assert response.status_code == 400
    body = response.get_json()
    assert body["error"] == "Invalid request"
    assert set(body["details"]) == {"loan_id", "amount"}


def test_non_json_body_returns_400(client):
    response = client.post("/payments", data="not json", content_type="text/plain")
    assert response.status_code == 400
    assert "body" in response.get_json()["details"]


def test_future_date_returns_400(client, today):
    tomorrow = (today + timedelta(days=1)).isoformat()
    response = client.post("/payments", json={"loan_id": 1001, "amount": 10, "payment_date": tomorrow})
    assert response.status_code == 400


def test_unknown_loan_returns_404(client):
    response = client.post("/payments", json={"loan_id": 999999, "amount": 10})
    assert response.status_code == 404
    assert "not found" in response.get_json()["error"]


def test_closed_loan_returns_409(client):
    response = client.post("/payments", json={"loan_id": 1002, "amount": 10})
    assert response.status_code == 409
    assert "Fully Paid" in response.get_json()["error"]


def test_wrong_method_returns_json_405(client):
    response = client.get("/payments")
    assert response.status_code == 405
    assert response.get_json() == {"error": "Method not allowed"}


# ---------- GET /users/<id>/payments ----------

def test_history_returns_all_payments_newest_first(client):
    response = client.get("/users/1/payments")
    assert response.status_code == 200
    body = response.get_json()
    assert body["user_id"] == 1
    assert body["payment_count"] == 3
    assert body["total_paid"] == "400.93"
    dates = [p["payment_date"] for p in body["payments"]]
    assert dates == ["2025-03-01", "2025-02-01", "2022-02-01"]
    assert {p["loan_id"] for p in body["payments"]} == {1001, 1002}


def test_history_includes_a_newly_recorded_payment(client):
    client.post("/payments", json={"loan_id": 1001, "amount": 123.03, "payment_date": "2025-04-01"})
    body = client.get("/users/1/payments").get_json()
    assert body["payment_count"] == 4
    assert body["payments"][0]["payment_date"] == "2025-04-01"


def test_user_with_loan_but_no_payments(client):
    body = client.get("/users/2/payments").get_json()
    assert body == {"user_id": 2, "payment_count": 0, "total_paid": "0.00", "payments": []}


def test_user_with_no_loans(client):
    response = client.get("/users/3/payments")
    assert response.status_code == 200
    assert response.get_json()["payments"] == []


def test_unknown_user_returns_404(client):
    response = client.get("/users/12345/payments")
    assert response.status_code == 404


def test_non_numeric_user_id_returns_404(client):
    assert client.get("/users/abc/payments").status_code == 404
