"""Load loans from the Kaggle Lending Club CSV into PostgreSQL.

Dataset: https://www.kaggle.com/datasets/wordsforthewise/lending-club
File used: accepted_2007_to_2018Q4.csv.gz  (pandas reads the .gz directly, no need to unzip)

Usage:
    python scripts/load_lending_club.py data/accepted_2007_to_2018Q4.csv.gz --limit 5000
    python scripts/load_lending_club.py data/sample_loans.csv          # tiny sample to try first

What it does, for each loan row:
  1. creates a user (the borrower)      -> users table
  2. creates the loan                   -> loans table
  3. rebuilds a monthly payment history -> payments table

Why step 3 is "rebuilt": the CSV has one row per loan with payment TOTALS
(total_pymnt, last_pymnt_d, last_pymnt_amnt), not one row per payment.
We turn those totals into monthly payments of `installment` plus one final
payment, so the payments add up exactly to total_pymnt.
"""
import argparse
import os
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd
import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import execute_values

# Only the columns we need. The full file has 151 columns.
COLUMNS = [
    "id", "loan_amnt", "term", "int_rate", "installment", "grade", "purpose",
    "emp_title", "annual_inc", "home_ownership", "addr_state",
    "issue_d", "loan_status", "total_pymnt", "last_pymnt_d", "last_pymnt_amnt",
]

CENT = Decimal("0.01")
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}


# ---------- small pure functions (unit tested in tests/test_loader.py) ----------

def to_money(value):
    """Turn a number into a Decimal rounded to cents. Returns None for missing values."""
    if value is None or pd.isna(value):
        return None
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def parse_lc_date(text):
    """Lending Club writes dates like 'Dec-2015'. Return date(2015, 12, 1), or None."""
    if not isinstance(text, str) or "-" not in text:
        return None
    month_name, year = text.strip().split("-")
    return date(int(year), MONTHS[month_name[:3].title()], 1)


def parse_term(text):
    """' 36 months' -> 36"""
    return int(str(text).strip().split()[0])


def parse_rate(value):
    """Interest rate may be 13.99 or '13.99%'. Return Decimal('13.99')."""
    return Decimal(str(value).strip().rstrip("%")).quantize(CENT)


def add_months(d, months):
    """Add whole months to a date that is on the 1st of a month."""
    month_index = d.month - 1 + months
    return date(d.year + month_index // 12, month_index % 12 + 1, 1)


def months_between(start, end):
    """Whole months from start to end, e.g. Dec-2015 -> Jul-2016 = 7."""
    return (end.year - start.year) * 12 + (end.month - start.month)


def build_payment_schedule(issue_date, installment, total_paid, last_payment_date):
    """Rebuild a list of (payment_date, amount) that adds up exactly to total_paid.

    - One regular payment of `installment` each month after the issue date,
      stopping the month before the last payment date.
    - Whatever is left over becomes one final payment on the last payment date.
      (For a loan paid off early, that final payment is the big payoff amount.)
    """
    if not total_paid or total_paid <= 0 or not installment or installment <= 0:
        return []

    n_regular = int(total_paid // installment)  # how many full installments the money covers
    if last_payment_date:
        n_regular = min(n_regular, months_between(issue_date, last_payment_date) - 1)
    n_regular = max(n_regular, 0)

    schedule = [(add_months(issue_date, k), installment) for k in range(1, n_regular + 1)]

    remainder = (total_paid - installment * n_regular).quantize(CENT)
    if remainder > 0:
        final_date = last_payment_date or add_months(issue_date, n_regular + 1)
        schedule.append((final_date, remainder))
    return schedule


def clean_row(row):
    """Convert one raw CSV row into clean Python values. Returns None if the row is unusable."""
    loan_id = pd.to_numeric(row["id"], errors="coerce")
    issue_date = parse_lc_date(row["issue_d"])
    if pd.isna(loan_id) or pd.isna(row["loan_amnt"]) or issue_date is None:
        return None  # the real file ends with a few summary lines that are not loans
    return {
        "loan_id": int(loan_id),
        "borrower_ref": f"LC-{int(loan_id)}",
        "employment_title": None if pd.isna(row["emp_title"]) else str(row["emp_title"]).strip()[:200],
        "annual_income": to_money(row["annual_inc"]),
        "home_ownership": None if pd.isna(row["home_ownership"]) else row["home_ownership"],
        "state": None if pd.isna(row["addr_state"]) else row["addr_state"],
        "loan_amount": to_money(row["loan_amnt"]),
        "term_months": parse_term(row["term"]),
        "interest_rate": parse_rate(row["int_rate"]),
        "installment": to_money(row["installment"]),
        "grade": None if pd.isna(row["grade"]) else row["grade"],
        "purpose": None if pd.isna(row["purpose"]) else row["purpose"],
        "issue_date": issue_date,
        "loan_status": row["loan_status"],
        "total_paid": to_money(row["total_pymnt"]),
        "last_payment_date": parse_lc_date(row["last_pymnt_d"]),
    }


# ---------- reading the CSV ----------

def read_loans(csv_path, limit):
    """Read the CSV in chunks (the full file is ~1.6 GB) and stop once we have `limit` clean rows."""
    loans = []
    reader = pd.read_csv(csv_path, usecols=COLUMNS, chunksize=100_000, low_memory=False)
    for chunk in reader:
        for row in chunk.to_dict("records"):
            loan = clean_row(row)
            if loan:
                loans.append(loan)
                if len(loans) >= limit:
                    return loans
    return loans


# ---------- writing to PostgreSQL ----------

def insert_loans(conn, loans):
    with conn.cursor() as cur:
        # 1. users
        execute_values(
            cur,
            """INSERT INTO users (borrower_ref, employment_title, annual_income, home_ownership, state)
               VALUES %s ON CONFLICT (borrower_ref) DO NOTHING""",
            [(l["borrower_ref"], l["employment_title"], l["annual_income"], l["home_ownership"], l["state"])
             for l in loans],
        )
        # look up the user_id the database gave each borrower
        cur.execute("SELECT borrower_ref, user_id FROM users WHERE borrower_ref = ANY(%s)",
                    ([l["borrower_ref"] for l in loans],))
        user_ids = dict(cur.fetchall())

        # 2. loans
        execute_values(
            cur,
            """INSERT INTO loans (loan_id, user_id, loan_amount, term_months, interest_rate, installment,
                                  grade, purpose, issue_date, loan_status)
               VALUES %s ON CONFLICT (loan_id) DO NOTHING""",
            [(l["loan_id"], user_ids[l["borrower_ref"]], l["loan_amount"], l["term_months"], l["interest_rate"],
              l["installment"], l["grade"], l["purpose"], l["issue_date"], l["loan_status"]) for l in loans],
        )

        # 3. payments (only for loans that have none yet, so re-running is safe)
        cur.execute("SELECT DISTINCT loan_id FROM payments WHERE loan_id = ANY(%s)", ([l["loan_id"] for l in loans],))
        already_loaded = {r[0] for r in cur.fetchall()}
        payment_rows = []
        for l in loans:
            if l["loan_id"] in already_loaded:
                continue
            for pay_date, amount in build_payment_schedule(
                    l["issue_date"], l["installment"], l["total_paid"], l["last_payment_date"]):
                payment_rows.append((l["loan_id"], amount, pay_date))
        execute_values(cur, "INSERT INTO payments (loan_id, amount, payment_date) VALUES %s",
                       payment_rows, page_size=5000)
    conn.commit()
    return len(payment_rows)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv_path", help="path to accepted_2007_to_2018Q4.csv.gz (or the sample CSV)")
    parser.add_argument("--limit", type=int, default=5000, help="how many loans to load (default 5000)")
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")

    print(f"Reading up to {args.limit} loans from {args.csv_path} ...")
    loans = read_loans(args.csv_path, args.limit)
    print(f"Read {len(loans)} clean loans. Writing to the database ...")

    with psycopg2.connect(url) as conn:
        n_payments = insert_loans(conn, loans)
    print(f"Done: {len(loans)} users, {len(loans)} loans, {n_payments} payments inserted.")


if __name__ == "__main__":
    main()
