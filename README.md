# Payment Tracker API

A small REST API for recording loan payments and fetching a user's payment history.
Built with **Python, Flask, PostgreSQL, pytest, GitHub Actions** and deployable to **AWS EC2 + RDS**.
Loans and borrowers come from the [Lending Club dataset on Kaggle](https://www.kaggle.com/datasets/wordsforthewise/lending-club).

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/health` | Health check: returns `{"status": "ok"}` while the app is running (does not touch the database) |
| `POST` | `/payments` | Record a payment on a loan. Body: `{"loan_id": 68407277, "amount": 250.00, "payment_date": "2026-01-15"}` (`payment_date` optional, defaults to today) |
| `GET` | `/users/<user_id>/payments` | A user's payment history across all their loans, newest first, with a total |

Status codes: `201` created · `200` OK · `400` invalid input (with a `details` object per field) · `404` loan or user not found · `409` loan is closed (Fully Paid / Charged Off).

## Database

```
users (user_id PK, borrower_ref, employment_title, annual_income, home_ownership, state)
  └── loans (loan_id PK, user_id FK, loan_amount, term_months, interest_rate, installment, grade, purpose, issue_date, loan_status)
        └── payments (payment_id PK, loan_id FK, amount, payment_date)
```

The payment history is one parameterized query joining all three tables (`app/routes.py`).

## Run it locally

```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # then put your PostgreSQL password in .env

# create the two databases once (psql or pgAdmin):
#   CREATE DATABASE payment_tracker;  CREATE DATABASE payment_tracker_test;

python scripts/init_db.py                                    # create tables
python scripts/load_lending_club.py data/sample_loans.csv    # try the 8-row sample first
python scripts/load_lending_club.py data/accepted_2007_to_2018Q4.csv.gz --limit 5000

python run.py                                                # http://localhost:5000
curl http://localhost:5000/users/1/payments
```

`data/sample_loans.csv` is a tiny made-up file in the same format as the Kaggle CSV, for testing the loader.

## About the payment data

The Lending Club CSV has one row per loan with payment totals (`total_pymnt`, `last_pymnt_d`), not one row per payment.
The loader rebuilds a monthly history: one `installment` per month after the issue date, plus a final payment on the
last payment date for whatever remains. The rebuilt payments always add up exactly to `total_pymnt`.
Lending Club's `member_id` column is empty, so each loan gets its own borrower in `users`.

## Tests

```bash
python scripts/init_db.py --test   # optional; the tests also do this
pytest -v
```

- `tests/test_validation.py`: input validation rules (no database)
- `tests/test_loader.py`: CSV cleaning and payment rebuilding (no database)
- `tests/test_health.py`: the `/health` endpoint (no database)
- `tests/test_api.py`: both endpoints against a real PostgreSQL test database (skipped if `TEST_DATABASE_URL` is unset)

GitHub Actions (`.github/workflows/tests.yml`) runs the whole suite on every pull request with a PostgreSQL 16 service container.
