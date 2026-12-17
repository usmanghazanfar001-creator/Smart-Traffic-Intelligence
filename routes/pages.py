"""Dashboard pages and the locally served Plotly bundle."""
import importlib.util
from pathlib import Path

from flask import Blueprint, abort, render_template, send_file

bp = Blueprint("pages", __name__)

PAGES = [
    ("overview", "/", "Overview"),
    ("simulation", "/simulation", "Traffic Simulation"),
    ("predictions", "/predictions", "ML Predictions"),
    ("ga", "/ga", "GA Optimization"),
    ("pso", "/pso", "PSO Optimization"),
    ("comparison", "/comparison", "Algorithm Comparison"),
    ("history", "/history", "Experiment History"),
    ("datasets", "/datasets", "Dataset Management"),
    ("settings", "/settings", "Settings"),
]


def plotly_bundle():
    spec = importlib.util.find_spec("plotly")
    if spec and spec.origin:
        path = Path(spec.origin).parent / "package_data" / "plotly.min.js"
        if path.is_file():
            return path
    return None


def _view(key, title):
    def view():
        return render_template(f"{key}.html", page=key, title=title, pages=PAGES,
                               has_plotly=plotly_bundle() is not None)
    return view


for _key, _url, _title in PAGES:
    bp.add_url_rule(_url, _key, _view(_key, _title))


@bp.get("/vendor/plotly.min.js")
def plotly_js():
    path = plotly_bundle()
    if path is None:
        abort(404)
    return send_file(path, mimetype="application/javascript", max_age=86400)
