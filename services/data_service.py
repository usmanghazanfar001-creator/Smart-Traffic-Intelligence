"""Datasets and models. Files are stored under generated names; clients only ever supply numeric ids."""
import re
import uuid
from pathlib import Path

import pandas as pd

from ml import data as mldata
from ml import model as mlmodel

from .validation import NotFoundError, ValidationError, dataclass_from, integer


class DataService:
    def __init__(self, db, upload_dir, model_dir):
        self.db = db
        self.upload_dir, self.model_dir = Path(upload_dir), Path(model_dir)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.model_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _clean_name(name):
        name = re.sub(r"[^\w .()-]", "_", str(name or "dataset")).strip()
        return name[:80] or "dataset"

    def _store(self, df, report, name):
        filename = f"{uuid.uuid4().hex}.csv"
        df.to_csv(self.upload_dir / filename, index=False)
        did = self.db.add_dataset(self._clean_name(name), report["source"], filename, len(df), report)
        return self.db.dataset(did)

    def upload(self, content: bytes, name: str):
        df, report = mldata.read_csv_bytes(content)
        return self._store(df, report, name)

    def generate(self, days=120, seed=7):
        days = integer(days, "days", 15, 1000)
        seed = integer(seed, "seed", 0, 2**31 - 1)
        df, report = mldata.clean(mldata.generate_synthetic(days, seed))
        report["seed"] = seed
        return self._store(df, report, f"SYNTHETIC {days} days (seed {seed})")

    def get(self, dataset_id):
        row = self.db.dataset(integer(dataset_id, "dataset_id", 1, 2**62))
        if not row:
            raise NotFoundError("dataset not found")
        return row

    def frame(self, dataset_id) -> pd.DataFrame:
        path = self.upload_dir / Path(self.get(dataset_id)["filename"]).name
        if not path.is_file():
            raise NotFoundError("dataset file is missing on disk")
        df = pd.read_csv(path, parse_dates=["timestamp"])
        df["imputed"] = df["imputed"].astype(bool)
        return df

    def preview(self, dataset_id, rows=168):
        df = self.frame(dataset_id).tail(rows)
        df = df.assign(timestamp=df["timestamp"].astype(str))
        return {"dataset": self.get(dataset_id),
                "rows": df.astype(object).where(df.notna(), None).to_dict("records")}

    def delete(self, dataset_id):
        row = self.get(dataset_id)
        for f in self.db.model_files(row["id"]):
            (self.model_dir / Path(f).name).unlink(missing_ok=True)
        (self.upload_dir / Path(row["filename"]).name).unlink(missing_ok=True)
        self.db.delete_dataset(row["id"])

    def train(self, dataset_id, params):
        rf = dataclass_from(mlmodel.RFParams, params, "model")
        row = self.get(dataset_id)
        bundle, report = mlmodel.train(self.frame(row["id"]), rf)
        filename = f"rf_{uuid.uuid4().hex}.joblib"
        mlmodel.save(bundle, self.model_dir / filename)
        return self.db.model(self.db.add_model(row["id"], filename, report))

    def model(self, model_id=None):
        if model_id is None:
            models = self.db.models()
            if not models:
                raise ValidationError("no trained model yet: train one on the ML Predictions page")
            return models[0]
        row = self.db.model(integer(model_id, "model_id", 1, 2**62))
        if not row:
            raise NotFoundError("model not found")
        return row

    def predict(self, model_id=None, horizon=4, origin="future", start_time=None):
        horizon = integer(horizon, "horizon", 1, 24)
        if origin not in ("future", "backtest"):
            raise ValidationError("origin must be 'future' or 'backtest'")
        row = self.model(model_id)
        path = self.model_dir / Path(row["filename"]).name
        if not path.is_file():
            raise NotFoundError("model file is missing on disk: retrain the model")
        bundle = mlmodel.load(path)
        df = self.frame(row["dataset_id"])
        start = None
        if origin == "backtest":
            test_start = pd.Timestamp(bundle["test_start"])
            if start_time:
                try:
                    when = pd.Timestamp(str(start_time)).tz_localize(None)
                except (ValueError, TypeError) as exc:
                    raise ValidationError("start_time is not a valid date/time") from exc
                if pd.isna(when) or when < test_start:
                    raise ValidationError(f"back-test start must not precede the test period ({test_start})")
            else:  # first 07:00 in the unseen test period
                morning = df[(df["timestamp"] >= test_start) & (df["timestamp"].dt.hour == 7)]
                when = morning["timestamp"].iloc[0] if len(morning) else test_start
            matches = df.index[df["timestamp"] >= when]
            if not len(matches) or matches[0] + horizon > len(df):
                raise ValidationError("back-test window extends beyond the data")
            start = int(matches[0])
        result = mlmodel.forecast(bundle, df, horizon, start)
        result.update(model_id=row["id"], dataset_name=row["dataset_name"], data_source=row["data_source"])
        return result
