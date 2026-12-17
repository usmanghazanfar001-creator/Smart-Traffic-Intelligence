"""Synthetic data generation and CSV validation for hourly directional vehicle counts."""
import io

import numpy as np
import pandas as pd

from simulation.engine import DIRECTIONS

COLUMNS = ["timestamp", *DIRECTIONS]
MAX_ROWS = 100_000
MIN_ROWS = 336  # two weeks of hourly data
MAX_FILL = 3    # longest gap (hours) forward-filled


def generate_synthetic(days: int = 120, seed: int = 7, start: str = "2025-01-06") -> pd.DataFrame:
    """SYNTHETIC hourly counts: daily peaks, weekday/weekend effect, daily noise and Poisson sampling."""
    if not 15 <= days <= 1000:
        raise ValueError("days must be between 15 and 1000")
    rng = np.random.default_rng(seed)
    ts = pd.date_range(start, periods=days * 24, freq="h")
    h = ts.hour.to_numpy()
    weekend = ts.dayofweek.to_numpy() >= 5

    def peak(centre, width):
        return np.exp(-0.5 * ((h - centre) / width) ** 2)

    morning, evening, midday = peak(8, 1.6), peak(17.5, 2.0), peak(13, 3.0)
    day_factor = np.repeat(rng.lognormal(0, 0.08, days), 24)
    profiles = {  # base, morning, evening, midday
        "north": (40, 620, 180, 220), "south": (35, 540, 220, 200),
        "east": (30, 160, 610, 200), "west": (30, 200, 530, 190),
    }
    data = {"timestamp": ts}
    for name, (base, m, e, mid) in profiles.items():
        commute = np.where(weekend, 0.3, 1.0)
        lam = base + commute * (m * morning + e * evening) + mid * midday * np.where(weekend, 1.3, 1.0)
        data[name] = rng.poisson(lam * day_factor * rng.lognormal(0, 0.07, len(ts)))
    df = pd.DataFrame(data)
    df["source"] = "synthetic"
    return df


def clean(df: pd.DataFrame):
    """Validate and regularise a raw frame. Returns (clean_df, report).

    Missing values and short gaps are forward-filled (past values only, so no future leakage).
    Rows containing filled values are flagged `imputed` and never used as training/test targets.
    """
    df = df.rename(columns=lambda c: str(c).strip().lower())
    missing_cols = [c for c in COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"missing required column(s): {', '.join(missing_cols)}")
    if len(df) == 0:
        raise ValueError("the file has no data rows")
    if len(df) > MAX_ROWS:
        raise ValueError(f"too many rows (limit {MAX_ROWS})")
    source = "synthetic" if "source" in df.columns and (df["source"].astype(str) == "synthetic").any() else "observed"
    df = df[COLUMNS].copy()
    report = {"input_rows": int(len(df))}

    ts = pd.to_datetime(df["timestamp"], errors="coerce", format="mixed", utc=False)
    if not pd.api.types.is_datetime64_any_dtype(ts):
        raise ValueError("timestamps must share one format and time zone")
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_localize(None)
    bad_ts = int(ts.isna().sum())
    if bad_ts > 0.05 * len(df):
        raise ValueError(f"{bad_ts} timestamps could not be parsed")
    df["timestamp"] = ts.dt.floor("h")
    df = df[df["timestamp"].notna()]

    invalid = 0
    for c in DIRECTIONS:
        raw = df[c]
        num = pd.to_numeric(raw, errors="coerce")
        if int((num.isna() & raw.notna()).sum()):
            raise ValueError(f"column '{c}' contains non-numeric values")
        bad = (num < 0) | np.isinf(num)
        invalid += int(bad.sum())
        df[c] = num.mask(bad)
    if invalid:
        raise ValueError(f"{invalid} negative or infinite vehicle counts found")

    dup = int(df["timestamp"].duplicated().sum())
    df = df.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
    if df.empty:
        raise ValueError("no valid rows remain")
    full = pd.date_range(df.index[0], df.index[-1], freq="h")
    if len(full) > MAX_ROWS:
        raise ValueError("the time span is too large")
    gaps = len(full) - len(df)
    df = df.reindex(full)
    imputed = df[list(DIRECTIONS)].isna().any(axis=1)
    missing_values = int(df[list(DIRECTIONS)].isna().sum().sum())
    df[list(DIRECTIONS)] = df[list(DIRECTIONS)].ffill(limit=MAX_FILL)
    df["imputed"] = imputed
    df.index.name = "timestamp"
    df = df.reset_index()
    if int((~df["imputed"]).sum()) < MIN_ROWS:
        raise ValueError(f"need at least {MIN_ROWS} complete hourly rows")
    report.update({"rows": int(len(df)), "unparsed_timestamps": bad_ts, "duplicates_removed": dup,
                   "missing_hours_inserted": int(gaps), "missing_values": missing_values,
                   "imputed_rows": int(imputed.sum()), "source": source,
                   "start": str(df["timestamp"].iloc[0]), "end": str(df["timestamp"].iloc[-1])})
    return df, report


def read_csv_bytes(content: bytes):
    if not content.strip():
        raise ValueError("the uploaded file is empty")
    try:
        raw = pd.read_csv(io.BytesIO(content), nrows=MAX_ROWS + 1)
    except Exception as exc:  # pandas raises several parser/encoding types
        raise ValueError(f"could not parse CSV: {type(exc).__name__}") from exc
    return clean(raw)
