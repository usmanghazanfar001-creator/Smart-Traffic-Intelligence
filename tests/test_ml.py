import numpy as np
import pandas as pd
import pytest

from ml import model as m
from ml.data import clean, generate_synthetic, read_csv_bytes

FAST = m.RFParams(n_estimators=10, max_depth=8)


@pytest.fixture(scope="module")
def trained(frame):
    return m.train(frame, FAST)


def test_synthetic_labelled_and_seeded():
    a, b = generate_synthetic(15, 1), generate_synthetic(15, 1)
    assert a.equals(b) and set(a["source"]) == {"synthetic"}
    assert clean(a)[1]["source"] == "synthetic"


def test_no_future_leakage_in_features(frame):
    changed = frame.copy()
    cut = 400
    changed.loc[cut:, m.DIRS] = 99999
    a, b = m.build_features(frame), m.build_features(changed)
    pd.testing.assert_frame_equal(a.loc[:cut], b.loc[:cut])


def test_chronological_split(frame):
    X_tr, _, X_te, _, _ = m.chronological_split(frame, 0.2)
    assert frame.loc[X_tr.index, "timestamp"].max() < frame.loc[X_te.index, "timestamp"].min()


def test_missing_values_and_gaps():
    df = generate_synthetic(20, 2)
    df.loc[200, "north"] = np.nan
    df = df.drop(index=[300, 301])
    out, rep = clean(df)
    assert rep["missing_values"] >= 1 and rep["missing_hours_inserted"] == 2 and rep["imputed_rows"] == 3
    assert out.loc[200, "north"] == out.loc[199, "north"]  # forward fill uses the past only
    X_tr, _, X_te, _, _ = m.chronological_split(out, 0.2)
    assert not {200, 300, 301} & set(X_tr.index.append(X_te.index))


def test_long_gap_is_not_invented():
    df = generate_synthetic(20, 2).drop(index=range(100, 120))
    out, _ = clean(df)
    assert out["north"].isna().sum() == 17


@pytest.mark.parametrize("content", [b"", b"a,b\n1,2\n", b"timestamp,north,south,east,west\n",
                                     b"timestamp,north,south,east,west\n2025-01-01,1,2,3,4\n"])
def test_bad_csv(content):
    with pytest.raises(ValueError):
        read_csv_bytes(content)


@pytest.mark.parametrize("value", [-5, "abc"])
def test_bad_values(value):
    df = generate_synthetic(20, 2).astype({"east": object})
    df.loc[5, "east"] = value
    with pytest.raises(ValueError):
        clean(df)


def test_train_predict_save_load(trained, frame, tmp_path):
    bundle, report = trained
    assert report["metrics"]["overall"]["r2"] > 0.8
    assert set(report["metrics"]["per_direction"]) == set(m.DIRS)
    m.save(bundle, tmp_path / "x.joblib")
    loaded = m.load(tmp_path / "x.joblib")
    a, b = m.forecast(bundle, frame, 4), m.forecast(loaded, frame, 4)
    assert a == b and len(a["predicted"]) == 4 and a["actual"] is None
    assert np.all(np.array(a["predicted"]) >= 0)


def test_training_reproducible(frame, trained):
    assert m.train(frame, FAST)[1]["metrics"] == trained[1]["metrics"]


def test_backtest_ignores_future(trained, frame):
    start = len(frame) - 24
    changed = frame.copy()
    changed.loc[start:, m.DIRS] = 0
    a, b = m.forecast(trained[0], frame, 4, start), m.forecast(trained[0], changed, 4, start)
    assert a["predicted"] == b["predicted"] and a["actual"] != b["actual"]
