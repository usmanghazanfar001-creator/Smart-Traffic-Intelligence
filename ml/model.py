"""Random Forest forecaster of next-hour vehicle counts for all four approaches."""
from dataclasses import asdict, dataclass

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from simulation.engine import DIRECTIONS

LAGS = (1, 2, 3, 24, 168)
WINDOWS = (3, 24)
DIRS = list(DIRECTIONS)


@dataclass(frozen=True)
class RFParams:
    n_estimators: int = 100
    max_depth: int = 16
    min_samples_leaf: int = 2
    test_fraction: float = 0.2
    seed: int = 42

    def validate(self):
        if not 10 <= self.n_estimators <= 500:
            raise ValueError("n_estimators must be between 10 and 500")
        if not 2 <= self.max_depth <= 40:
            raise ValueError("max_depth must be between 2 and 40")
        if not 1 <= self.min_samples_leaf <= 50:
            raise ValueError("min_samples_leaf must be between 1 and 50")
        if not 0.05 <= self.test_fraction <= 0.5:
            raise ValueError("test_fraction must be between 0.05 and 0.5")
        return self


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Features for row t use the calendar of t and counts strictly before t."""
    ts = df["timestamp"]
    feats = {
        "hour": ts.dt.hour, "dayofweek": ts.dt.dayofweek,
        "hour_sin": np.sin(2 * np.pi * ts.dt.hour / 24), "hour_cos": np.cos(2 * np.pi * ts.dt.hour / 24),
        "weekend": (ts.dt.dayofweek >= 5).astype(int),
    }
    for d in DIRS:
        past = df[d].shift(1)
        for lag in LAGS:
            feats[f"{d}_lag{lag}"] = df[d].shift(lag)
        for w in WINDOWS:
            feats[f"{d}_mean{w}"] = past.rolling(w).mean()
            feats[f"{d}_std{w}"] = past.rolling(w).std()
    return pd.DataFrame(feats, index=df.index)


def chronological_split(df: pd.DataFrame, test_fraction: float):
    """Return (X_train, y_train, X_test, y_test, t_test). Every training time precedes every test time."""
    X = build_features(df)
    usable = X.notna().all(axis=1) & df[DIRS].notna().all(axis=1)
    if "imputed" in df:
        usable &= ~df["imputed"].astype(bool)
    idx = np.flatnonzero(usable.to_numpy())
    if len(idx) < 100:
        raise ValueError("not enough complete rows after feature construction (need 100)")
    cut = int(len(idx) * (1 - test_fraction))
    tr, te = idx[:cut], idx[cut:]
    return X.iloc[tr], df[DIRS].iloc[tr], X.iloc[te], df[DIRS].iloc[te], df["timestamp"].iloc[te]


def metrics(y_true, y_pred) -> dict:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)

    def one(a, b):
        return {"mae": float(mean_absolute_error(a, b)), "rmse": float(np.sqrt(mean_squared_error(a, b))),
                "r2": float(r2_score(a, b))}

    return {"overall": one(y_true, y_pred),
            "per_direction": {d: one(y_true[:, i], y_pred[:, i]) for i, d in enumerate(DIRS)}}


def train(df: pd.DataFrame, params: RFParams = RFParams()):
    p = params.validate()
    X_tr, y_tr, X_te, y_te, t_te = chronological_split(df, p.test_fraction)
    model = RandomForestRegressor(n_estimators=p.n_estimators, max_depth=p.max_depth,
                                  min_samples_leaf=p.min_samples_leaf, random_state=p.seed, n_jobs=1)
    model.fit(X_tr, y_tr.to_numpy())
    pred = model.predict(X_te)
    # reference forecast: same hour one week earlier
    naive = X_te[[f"{d}_lag168" for d in DIRS]].to_numpy()
    importance = sorted(zip(X_tr.columns, model.feature_importances_), key=lambda kv: -kv[1])[:12]
    n = min(len(t_te), 168)
    report = {
        "params": asdict(p), "train_rows": len(X_tr), "test_rows": len(X_te),
        "train_end": str(df.loc[X_tr.index[-1], "timestamp"]), "test_start": str(t_te.iloc[0]),
        "metrics": metrics(y_te, pred), "naive_weekly_metrics": metrics(y_te, naive),
        "importance": [{"feature": f, "value": float(v)} for f, v in importance],
        "test_sample": {
            "timestamps": [str(t) for t in t_te.iloc[-n:]],
            "actual": {d: y_te[d].iloc[-n:].tolist() for d in DIRS},
            "predicted": {d: pred[-n:, i].round(1).tolist() for i, d in enumerate(DIRS)},
        },
    }
    bundle = {"model": model, "features": list(X_tr.columns), "test_start": report["test_start"]}
    return bundle, report


def forecast(bundle, df: pd.DataFrame, horizon: int = 4, start: int | None = None) -> dict:
    """Recursive multi-step forecast of rows start..start+horizon-1 using only data before `start`.

    start=None forecasts beyond the end of the data. Otherwise it is a back-test and actuals are returned.
    """
    if not 1 <= horizon <= 24:
        raise ValueError("horizon must be between 1 and 24 hours")
    n = len(df)
    start = n if start is None else int(start)
    if not max(LAGS) + 1 <= start <= n:
        raise ValueError(f"start must be between {max(LAGS) + 1} and {n}")
    if start < n and start + horizon > n:
        raise ValueError("back-test window extends beyond the data")
    hist = df.iloc[:start][["timestamp", *DIRS]].tail(max(LAGS) + max(WINDOWS)).reset_index(drop=True)
    hist[DIRS] = hist[DIRS].astype(float)
    if hist[DIRS].tail(max(LAGS)).isna().any().any():
        hist[DIRS] = hist[DIRS].ffill()
    out_t, out_y = [], []
    for _ in range(horizon):
        nxt = hist["timestamp"].iloc[-1] + pd.Timedelta(hours=1)
        row = pd.DataFrame({"timestamp": [nxt], **{d: [np.nan] for d in DIRS}})
        hist = pd.concat([hist, row], ignore_index=True)
        x = build_features(hist).iloc[[-1]][bundle["features"]]
        if x.isna().any().any():
            raise ValueError("recent history has gaps too long to build features")
        y = np.clip(bundle["model"].predict(x)[0], 0, None)
        hist.loc[hist.index[-1], DIRS] = y
        out_t.append(str(nxt))
        out_y.append([round(float(v), 1) for v in y])
    result = {"timestamps": out_t, "predicted": out_y, "directions": DIRS,
              "mode": "future" if start == n else "backtest", "actual": None}
    if start < n:
        window = df.iloc[start:start + horizon]
        bad = window[DIRS].isna().any().any() or ("imputed" in window and window["imputed"].any())
        if not bad:
            result["actual"] = window[DIRS].astype(float).values.tolist()
    return result


def save(bundle, path):
    joblib.dump(bundle, path, compress=3)


def load(path):
    """Only load files this application wrote itself: Joblib/pickle files can execute code."""
    return joblib.load(path)
