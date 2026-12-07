-- Payment Tracker API: database schema
-- Three tables: users -> loans -> payments
-- Running this file DROPS existing tables first, so it gives you a clean database.

DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS loans;
DROP TABLE IF EXISTS users;

-- One row per borrower.
CREATE TABLE users (
    user_id          SERIAL PRIMARY KEY,
    borrower_ref     TEXT UNIQUE NOT NULL,          -- where the borrower came from, e.g. 'LC-68407277'
    employment_title TEXT,
    annual_income    NUMERIC(12, 2),
    home_ownership   TEXT,
    state            CHAR(2),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- One row per loan. loan_id is the Lending Club loan id, so you can trace any row back to the CSV.
CREATE TABLE loans (
    loan_id        BIGINT PRIMARY KEY,
    user_id        INTEGER NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    loan_amount    NUMERIC(12, 2) NOT NULL CHECK (loan_amount > 0),
    term_months    INTEGER NOT NULL CHECK (term_months IN (36, 60)),
    interest_rate  NUMERIC(5, 2) NOT NULL,         -- percent, e.g. 13.99
    installment    NUMERIC(10, 2) NOT NULL,        -- the scheduled monthly payment
    grade          CHAR(1),
    purpose        TEXT,
    issue_date     DATE NOT NULL,
    loan_status    TEXT NOT NULL
);

-- One row per payment made on a loan.
CREATE TABLE payments (
    payment_id    SERIAL PRIMARY KEY,
    loan_id       BIGINT NOT NULL REFERENCES loans (loan_id) ON DELETE CASCADE,
    amount        NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    payment_date  DATE NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes make the JOIN in "get a user's payment history" fast.
CREATE INDEX idx_loans_user_id ON loans (user_id);
CREATE INDEX idx_payments_loan_id ON payments (loan_id);
