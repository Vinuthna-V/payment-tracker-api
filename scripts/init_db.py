"""Create (or re-create) the tables by running db/schema.sql.

Usage:
    python scripts/init_db.py                 # uses DATABASE_URL from .env
    python scripts/init_db.py --test          # uses TEST_DATABASE_URL instead
"""
import argparse
import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def apply_schema(database_url):
    with psycopg2.connect(database_url) as conn, conn.cursor() as cur:
        cur.execute(SCHEMA_FILE.read_text())
    # leaving the "with" block commits the transaction


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--test", action="store_true", help="use TEST_DATABASE_URL")
    args = parser.parse_args()

    var = "TEST_DATABASE_URL" if args.test else "DATABASE_URL"
    url = os.environ.get(var)
    if not url:
        raise SystemExit(f"{var} is not set. Copy .env.example to .env and fill it in.")

    apply_schema(url)
    print(f"Schema created using {var}: tables users, loans, payments are ready.")


if __name__ == "__main__":
    main()
