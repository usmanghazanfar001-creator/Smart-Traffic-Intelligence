"""Smart Traffic Intelligence - Flask entry point.

ML-Based Traffic Prediction and Signal Optimization Using Evolutionary Computation
Authors: Usman Ghazanfar and Arman Butt
"""
import os
from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from database.db import Database
from routes import api, pages
from services.data_service import DataService
from services.experiment_service import ExperimentService
from services.validation import NotFoundError

BASE = Path(__file__).resolve().parent

try:
    from dotenv import load_dotenv

    load_dotenv(BASE / ".env")
except ImportError:  # optional
    pass


def _path(env, default):
    p = Path(os.environ.get(env) or default)
    return p if p.is_absolute() else BASE / p


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE=_path("STI_DATABASE", "data/private/traffic.db"),
        UPLOAD_DIR=_path("STI_UPLOAD_DIR", "data/private/uploads"),
        MODEL_DIR=_path("STI_MODEL_DIR", "models/trained"),
        SAMPLE_CSV=BASE / "data" / "sample_synthetic_traffic.csv",
        AUTO_SEED=True,
        MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    )
    app.config.update(overrides or {})
    app.json.sort_keys = False

    db = Database(app.config["DATABASE"])
    data = DataService(db, app.config["UPLOAD_DIR"], app.config["MODEL_DIR"])
    app.extensions.update(db=db, data_service=data, experiment_service=ExperimentService(db, data))

    sample = Path(app.config["SAMPLE_CSV"])
    if app.config["AUTO_SEED"] and not db.datasets() and sample.is_file():
        data.upload(sample.read_bytes(), "SYNTHETIC sample dataset")

    app.register_blueprint(pages.bp)
    app.register_blueprint(api.bp)

    @app.errorhandler(ValueError)
    def bad_request(exc):
        return jsonify(error=str(exc)), 400

    @app.errorhandler(NotFoundError)
    def not_found(exc):
        return jsonify(error=str(exc)), 404

    @app.errorhandler(HTTPException)
    def http_error(exc):
        if request.path.startswith("/api/"):
            return jsonify(error=exc.description), exc.code
        return exc

    @app.errorhandler(Exception)
    def unexpected(exc):
        app.logger.exception("unhandled error")
        return jsonify(error="internal server error (see the server log)"), 500

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        return resp

    return app


if __name__ == "__main__":
    create_app().run(host=os.environ.get("STI_HOST", "127.0.0.1"), port=int(os.environ.get("STI_PORT", "5000")),
                     debug=False, threaded=True)
