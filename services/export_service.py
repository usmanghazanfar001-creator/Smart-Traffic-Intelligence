"""Export stored experiments as CSV or a Matplotlib PNG."""
import csv
import io

import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure  # noqa: E402  (object API: thread safe)

from database.db import METRIC_COLS  # noqa: E402


def _safe(value):
    """Neutralise spreadsheet formula injection in text cells."""
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@" else value


def to_csv(exp) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["experiment_id", "name", "demand_source", "algorithm", "split", *METRIC_COLS])
    for m in exp["metrics"]:
        w.writerow([exp["id"], _safe(exp["name"]), _safe(exp["demand_source"]), m["algorithm"], m["split"],
                    *(round(m[k], 4) for k in METRIC_COLS)])
    return buf.getvalue()


def to_png(exp) -> bytes:
    split = "evaluation" if exp["kind"] != "simulation" else "single seed"
    rows = [m for m in exp["metrics"] if m["split"] == split]
    searches = exp["result"].get("searches", {})
    fig = Figure(figsize=(max(15, 3.2 * len(rows)), 4.8) if searches else (8, 4.2), layout="constrained")
    axes = fig.subplots(1, 3 if searches else 2)
    names = [m["algorithm"].replace(" ", "\n") for m in rows]
    palette = {"Fixed-Time": "#64748b", "Webster static": "#a78bfa", "Webster per-interval": "#7c3aed",
               "Webster full static": "#f59e0b", "Webster full per-interval": "#b45309",
               "GA": "#2f81f7", "PSO": "#22d3ee"}
    colors = [palette.get(m["algorithm"], "#2f81f7") for m in rows]
    for ax, key, title in ((axes[0], "avg_wait", "Average wait (s)"), (axes[1], "avg_queue", "Average total queue (veh)")):
        bars = ax.bar(names, [m[key] for m in rows], color=colors)
        ax.bar_label(bars, fmt="%.1f")
        ax.set_title(title)
    if searches:
        for name, s in searches.items():
            axes[2].plot([h["evaluations"] for h in s["history"]], [h["best"] for h in s["history"]], label=name, color=palette[name])
        axes[2].set(title="Convergence (training seeds)", xlabel="fitness evaluations", ylabel="best fitness")
        axes[2].legend()
    fig.suptitle(f"Experiment #{exp['id']} - SIMULATION results - {exp['demand_source']}", fontsize=10)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130)
    return buf.getvalue()
