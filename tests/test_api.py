import io

import pytest

from conftest import FAST_GA, FAST_PSO, HEADERS
from ml.data import generate_synthetic

SHORT = {"config": {"duration": 300}, "ga": FAST_GA, "pso": FAST_PSO, "train_seeds": [1], "eval_seeds": [2, 3]}


def post(client, url, json=None):
    return client.post(url, json={} if json is None else json, headers=HEADERS)


@pytest.mark.parametrize("url", ["/", "/simulation", "/predictions", "/ga", "/pso", "/comparison", "/history",
                                 "/datasets", "/settings", "/api/dashboard", "/api/scenarios", "/static/js/common.js"])
def test_pages(client, url):
    assert client.get(url).status_code == 200


def test_simulation_and_history_persist(make_app):
    client = make_app().test_client()
    a = post(client, "/api/simulate", {"config": {"duration": 120}, "seed": 4}).get_json()
    b = post(client, "/api/simulate", {"config": {"duration": 120}, "seed": 4}).get_json()
    assert a["metrics"] == b["metrics"] and len(a["timeline"]) == 120
    again = make_app().test_client()  # new app, same database file
    assert len(again.get("/api/history").get_json()) == 2
    item = again.get(f"/api/history/{a['id']}").get_json()
    assert item["metrics"][0]["avg_wait"] == pytest.approx(a["metrics"]["avg_wait"])


@pytest.mark.parametrize("url", ["/api/optimize/ga", "/api/optimize/pso", "/api/compare"])
def test_optimisation_endpoints(client, url):
    r = post(client, url, SHORT)
    assert r.status_code == 200, r.get_json()
    data = r.get_json()
    assert "Fixed-Time" in data["results"]
    for fmt, magic in (("csv", b"experiment_id"), ("png", b"\x89PNG"), ("json", b"{")):
        out = client.get(f"/api/history/{data['id']}/export?format={fmt}")
        assert out.status_code == 200 and out.data.startswith(magic)
    assert client.delete(f"/api/history/{data['id']}", headers=HEADERS).status_code == 200
    assert client.get(f"/api/history/{data['id']}").status_code == 404


def test_ml_flow_and_prediction_driven_optimisation(client):
    ds = client.get("/api/datasets").get_json()[0]
    assert ds["source"] == "synthetic"
    r = post(client, "/api/models/train", {"dataset_id": ds["id"], "params": {"n_estimators": 10, "max_depth": 8}})
    assert r.status_code == 201, r.get_json()
    mid = r.get_json()["id"]
    f = post(client, "/api/predict", {"model_id": mid, "horizon": 3}).get_json()
    assert len(f["predicted"]) == 3
    r = post(client, "/api/compare", {**SHORT, "demand": {"mode": "prediction", "model_id": mid, "origin": "backtest"}})
    assert r.status_code == 200, r.get_json()
    assert set(r.get_json()["realized"]) == {"Fixed-Time", "Webster static", "Webster per-interval", "GA", "PSO"}
    early = post(client, "/api/predict", {"model_id": mid, "origin": "backtest", "start_time": "2025-01-20T00:00"})
    assert early.status_code == 400  # inside the training period
    assert client.delete(f"/api/datasets/{ds['id']}", headers=HEADERS).status_code == 200
    assert client.get("/api/models").get_json() == []


def test_upload(client):
    csv = generate_synthetic(20, 1).drop(columns="source").to_csv(index=False).encode()
    r = client.post("/api/datasets/upload", data={"file": (io.BytesIO(csv), "../../evil.csv")}, headers=HEADERS)
    assert r.status_code == 201 and r.get_json()["source"] == "observed"
    assert "/" not in r.get_json()["name"] and "/" not in r.get_json()["filename"]
    bad = client.post("/api/datasets/upload", data={"file": (io.BytesIO(b"x"), "a.txt")}, headers=HEADERS)
    assert bad.status_code == 400


@pytest.mark.parametrize("url,payload", [
    ("/api/simulate", {"config": {"duration": 5}}),
    ("/api/simulate", {"config": {"evil": 1}}),
    ("/api/simulate", {"demand": {"mode": "scenario", "scenario": "nope"}}),
    ("/api/simulate", {"demand": {"mode": "custom", "rates": [[1, 2]]}}),
    ("/api/simulate", {"plan": [[1, 59]]}),
    ("/api/simulate", {"seed": -1}),
    ("/api/simulate", {"seed": "abc"}),
    ("/api/optimize/ga", {"ga": {"population": 1}}),
    ("/api/compare", {"train_seeds": [1], "eval_seeds": [1]}),
    ("/api/compare", {"ga": {"population": 200, "generations": 300}}),
    ("/api/predict", {}),
    ("/api/models/train", {"dataset_id": "../etc"}),
])
def test_validation_errors(client, url, payload):
    r = post(client, url, payload)
    assert r.status_code == 400 and r.get_json()["error"]


def test_errors_and_header(client):
    assert client.post("/api/simulate", json={}).status_code == 403
    assert client.get("/api/history/999").status_code == 404
    assert client.get("/api/datasets/999").status_code == 404
    assert client.get("/api/nothing").get_json()["error"]
    assert client.post("/api/simulate", data="[", headers=HEADERS, content_type="application/json").status_code == 400


def test_settings_persist_and_validate(make_app):
    client = make_app().test_client()
    ok = client.put("/api/settings", json={"config": {"duration": 600}}, headers=HEADERS)
    assert ok.status_code == 200
    assert make_app().test_client().get("/api/settings").get_json()["config"]["duration"] == 600
    bad = client.put("/api/settings", json={"config": {"duration": 1}}, headers=HEADERS)
    assert bad.status_code == 400
    assert client.get("/api/settings").get_json()["config"]["duration"] == 600
    assert client.delete("/api/settings", headers=HEADERS).get_json()["config"]["duration"] == 1800


def test_variable_cycle_api_and_png(client):
    r = post(client, "/api/compare", {**SHORT, "config": {"duration": 300, "variable_cycle": 1}})
    assert r.status_code == 200, r.get_json()
    data = r.get_json()
    assert "Webster full per-interval" in data["results"]
    assert client.get(f"/api/history/{data['id']}/export?format=png").data.startswith(b"\x89PNG")
    assert post(client, "/api/simulate", {"config": {"variable_cycle": 3}}).status_code == 400


@pytest.mark.parametrize("name", ["favicon.ico", "favicon-32.png", "apple-touch-icon.png", "logo.png"])
def test_brand_assets(client, name):
    assert client.get(f"/static/img/{name}").status_code == 200
    page = client.get("/").data
    assert b"favicon.ico" in page and b"NOVIQO TECH" in page and b"Arman" not in page
