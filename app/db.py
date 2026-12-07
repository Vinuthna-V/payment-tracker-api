"""Database helpers: one PostgreSQL connection per request."""
import psycopg2
import psycopg2.extras
from flask import current_app, g


def get_db():
    """Open a connection the first time it is needed during a request, then reuse it."""
    if "db" not in g:
        url = current_app.config["DATABASE_URL"]
        if not url:
            raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
        # RealDictCursor returns each row as a dict: row["amount"] instead of row[2]
        g.db = psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)
    return g.db


def close_db(_error=None):
    """Close the connection at the end of every request."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)
