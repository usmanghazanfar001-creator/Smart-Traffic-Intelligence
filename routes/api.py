"""JSON API."""
from flask import Blueprint, Response, current_app, jsonify, request

from services import export_service
from services.validation import NotFoundError, ValidationError, integer
from simulation.scenarios import SCENARIOS

bp = Blueprint("api", __name__, url_prefix="/api")


def data():
    return current_app.extensions["data_service"]


def experiments():
    return current_app.extensions["experiment_service"]


def db():
    return current_app.extensions["db"]


def body():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValidationError("request body must be a JSON object")
    return payload


@bp.before_request
def require_app_header():
    # a custom header cannot be sent cross-site without a CORS preflight, which we never grant
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Requested-With") != "STI":
        return jsonify(error="missing header X-Requested-With: STI"), 403


@bp.get("/dashboard")
def dashboard():
    datasets, models = db().datasets(), db().models()
    latest = None
    if datasets:
        d = datasets[0]
        rows = data().preview(d["id"], 48)["rows"]
        latest = {"dataset": {k: d[k] for k in ("id", "name", "source", "rows")}, "rows": rows}
    comparisons = db().experiments("comparison", 1)
    comparison = db().experiment(comparisons[0]["id"]) if comparisons else None
    return jsonify(
        status={"api": "ok", "live_sensor_feed": False},
        counts={"datasets": len(datasets), "models": len(models), "experiments": len(db().experiments(limit=100000))},
        latest_data=latest,
        latest_model=models[0] if models else None,
        latest_comparison=comparison,
    )


@bp.get("/scenarios")
def scenarios():
    return jsonify(SCENARIOS)


@bp.get("/datasets")
def list_datasets():
    return jsonify(db().datasets())


@bp.post("/datasets/upload")
def upload():
    f = request.files.get("file")
    if f is None or not f.filename:
        raise ValidationError("attach a CSV file in the 'file' field")
    if not f.filename.lower().endswith(".csv"):
        raise ValidationError("only .csv files are accepted")
    return jsonify(data().upload(f.read(), f.filename)), 201


@bp.post("/datasets/generate")
def generate():
    p = body()
    return jsonify(data().generate(p.get("days", 120), p.get("seed", 7))), 201


@bp.get("/datasets/<int:i>")
def preview(i):
    return jsonify(data().preview(i))


@bp.delete("/datasets/<int:i>")
def delete_dataset(i):
    data().delete(i)
    return jsonify(deleted=i)


@bp.get("/models")
def models():
    return jsonify(db().models())


@bp.post("/models/train")
def train():
    p = body()
    return jsonify(data().train(p.get("dataset_id"), p.get("params"))), 201


@bp.post("/predict")
def predict():
    p = body()
    return jsonify(data().predict(p.get("model_id"), p.get("horizon", 4), p.get("origin", "future"), p.get("start_time")))


@bp.post("/simulate")
def simulate_route():
    return jsonify(experiments().simulate(body()))


@bp.post("/optimize/ga")
def optimize_ga():
    return jsonify(experiments().optimize(body(), ("ga",), "ga"))


@bp.post("/optimize/pso")
def optimize_pso():
    return jsonify(experiments().optimize(body(), ("pso",), "pso"))


@bp.post("/compare")
def compare():
    return jsonify(experiments().optimize(body(), ("ga", "pso"), "comparison"))


@bp.get("/history")
def history():
    kind = request.args.get("kind")
    if kind and kind not in ("simulation", "ga", "pso", "comparison"):
        raise ValidationError("unknown experiment kind")
    return jsonify(db().experiments(kind))


def _experiment(i):
    exp = db().experiment(integer(i, "id", 1, 2**62))
    if not exp:
        raise NotFoundError("experiment not found")
    return exp


@bp.get("/history/<int:i>")
def history_item(i):
    return jsonify(_experiment(i))


@bp.delete("/history/<int:i>")
def history_delete(i):
    _experiment(i)
    db().delete_experiment(i)
    return jsonify(deleted=i)


@bp.get("/history/<int:i>/export")
def export(i):
    exp = _experiment(i)
    fmt = request.args.get("format", "json")
    if fmt == "json":
        resp = jsonify(exp)
    elif fmt == "csv":
        resp = Response(export_service.to_csv(exp), mimetype="text/csv")
    elif fmt == "png":
        resp = Response(export_service.to_png(exp), mimetype="image/png")
    else:
        raise ValidationError("format must be json, csv or png")
    resp.headers["Content-Disposition"] = f'attachment; filename="experiment_{exp["id"]}.{fmt}"'
    return resp


@bp.get("/settings")
def get_settings():
    return jsonify(experiments().settings())


@bp.put("/settings")
def put_settings():
    return jsonify(experiments().update_settings(body()))


@bp.delete("/settings")
def reset_settings():
    db().clear_settings()
    return jsonify(experiments().settings())
