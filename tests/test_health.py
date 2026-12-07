"""Test for the health check endpoint (no database needed)."""
from app import create_app


def test_health_returns_ok():
    # DATABASE_URL is None: /health must work even when no database is configured.
    app = create_app({"DATABASE_URL": None, "TESTING": True})
    response = app.test_client().get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
