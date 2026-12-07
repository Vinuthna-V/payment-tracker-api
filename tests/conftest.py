"""Shared pytest fixtures.

API tests need a real PostgreSQL test database. Set TEST_DATABASE_URL (in .env or the
environment). If it is not set, the API tests are skipped and only the pure unit tests run.
"""
import os
from datetime import date

import psycopg2
import pytest
from dotenv import load_dotenv

from app import create_app
from scripts.init_db import apply_schema

load_dotenv()
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def test_db_url():
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set, skipping database tests")
    apply_schema(TEST_DATABASE_URL)  # fresh tables once per test run
    return TEST_DATABASE_URL


@pytest.fixture()
def seeded_db(test_db_url):
    """Empty the tables, then insert a small known dataset before EVERY test.

    user 1 -> loan 1001 (Current) with 2 payments, loan 1002 (Fully Paid) with 1 payment
    user 2 -> loan 2001 (Current) with no payments
    user 3 -> no loans at all
    """
    conn = psycopg2.connect(test_db_url)
    with conn, conn.cursor() as cur:
        cur.execute("TRUNCATE payments, loans, users RESTART IDENTITY CASCADE")
        cur.execute("""
            INSERT INTO users (borrower_ref, employment_title, annual_income, home_ownership, state) VALUES
              ('LC-TEST-1', 'Teacher', 55000, 'RENT', 'TX'),
              ('LC-TEST-2', 'Nurse',   72000, 'OWN',  'NY'),
              ('LC-TEST-3', 'Analyst', 64000, 'RENT', 'CA')
        """)
        cur.execute("""
            INSERT INTO loans (loan_id, user_id, loan_amount, term_months, interest_rate, installment,
                               grade, purpose, issue_date, loan_status) VALUES
              (1001, 1, 3600.00, 36, 13.99, 123.03, 'C', 'debt_consolidation', '2025-01-01', 'Current'),
              (1002, 1, 5000.00, 36,  7.21, 154.87, 'A', 'car',                '2022-01-01', 'Fully Paid'),
              (2001, 2, 9000.00, 60, 10.78, 194.70, 'B', 'home_improvement',   '2025-06-01', 'Current')
        """)
        cur.execute("""
            INSERT INTO payments (loan_id, amount, payment_date) VALUES
              (1001, 123.03, '2025-02-01'),
              (1001, 123.03, '2025-03-01'),
              (1002, 154.87, '2022-02-01')
        """)
    conn.close()
    yield test_db_url


@pytest.fixture()
def client(seeded_db):
    app = create_app({"DATABASE_URL": seeded_db, "TESTING": True})
    return app.test_client()


@pytest.fixture()
def today():
    return date.today()
