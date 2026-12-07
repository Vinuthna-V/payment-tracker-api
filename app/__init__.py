"""Application factory: builds and configures the Flask app."""
import os

from dotenv import load_dotenv
from flask import Flask, jsonify

from . import db
from .routes import bp


def create_app(config=None):
    load_dotenv()  # reads variables from a .env file, if there is one

    app = Flask(__name__)
    app.config["DATABASE_URL"] = os.environ.get("DATABASE_URL")
    if config:
        app.config.update(config)

    db.init_app(app)
    app.register_blueprint(bp)

    # Return JSON (not HTML) for errors, because this is an API.
    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Not found"), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify(error="Method not allowed"), 405

    @app.errorhandler(500)
    def server_error(_error):
        return jsonify(error="Internal server error"), 500

    return app
