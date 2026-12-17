"""Constraint handling by repair: every candidate becomes a valid integer-second plan.

Fixed budget (variable_cycle=0): ns + ew = green_budget.  Variable cycle: each green only obeys min/max.
"""
import numpy as np


def ns_bounds(cfg):
    """Feasible NS-green range given min/max green on both phases and the fixed budget."""
    return max(cfg.min_green, cfg.green_budget - cfg.max_green), min(cfg.max_green, cfg.green_budget - cfg.min_green)


def repair(genes, cfg) -> np.ndarray:
    """Project (K, 2) real values onto {ns+ew=budget, min<=g<=max}, whole seconds.

    Orthogonal projection onto the budget line (split the surplus equally), then clip and round.
    NaN/inf genes fall back to an equal split.
    """
    g = np.array(genes, dtype=float).reshape(-1, 2)
    half = cfg.green_budget / 2.0
    g = np.where(np.isfinite(g), g, half)
    if cfg.variable_cycle:
        return np.rint(np.clip(g, cfg.min_green, cfg.max_green)).astype(int)
    lo, hi = ns_bounds(cfg)
    ns = g[:, 0] + (cfg.green_budget - g.sum(axis=1)) / 2.0
    ns = np.rint(np.clip(ns, lo, hi)).astype(int)
    return np.column_stack([ns, cfg.green_budget - ns])


def fixed_plan(cfg, k: int, ns_green=None) -> np.ndarray:
    """Fixed-time baseline: the same split (equal by default) in every interval."""
    ns = cfg.green_budget / 2.0 if ns_green is None else float(ns_green)
    return repair(np.tile([ns, cfg.green_budget - ns], (k, 1)), cfg)


def webster_plan(demand, cfg, per_interval: bool = True) -> np.ndarray:
    """Webster (1958) green split: effective green proportional to each phase's critical flow ratio.

    y_phase = max(approach flow in the phase) / saturation flow
    g_phase = L + (G - 2L) * y_phase / (y_NS + y_EW),  L = start-up lost time
    Only the split rule is used: the cycle length stays fixed so all controllers share one budget.
    per_interval=False derives one split from the mean demand of the whole horizon.
    """
    d = np.asarray(demand, dtype=float).reshape(-1, 4)
    k = d.shape[0]
    if not per_interval:
        d = d.mean(axis=0, keepdims=True)
    y = np.column_stack([d[:, :2].max(axis=1), d[:, 2:].max(axis=1)]) / (cfg.saturation_rate * 3600.0)
    total = y.sum(axis=1)
    share = np.divide(y[:, 0], total, out=np.full(len(y), 0.5), where=total > 0)
    ns = cfg.startup_lost + (cfg.green_budget - 2 * cfg.startup_lost) * share
    plan = repair(np.column_stack([ns, cfg.green_budget - ns]), cfg)
    return plan if per_interval else np.tile(plan, (k, 1))


def webster_full_plan(demand, cfg, per_interval: bool = True) -> np.ndarray:
    """Webster (1958) cycle length and split; needs variable_cycle=1.

    L  = lost time per cycle = 2 * (start-up lost + amber + all-red)   (nothing departs during amber)
    C0 = (1.5 L + 5) / (1 - Y),  Y = y_NS + y_EW
    g_phase = (C0 - L) * y_phase / Y + start-up lost
    C0 is limited to the cycles allowed by min/max green; Y >= 1 (over-saturated) uses the longest cycle.
    Each green is finally clipped to its limits.
    """
    if not cfg.variable_cycle:
        raise ValueError("full Webster needs variable_cycle=1")
    d = np.asarray(demand, dtype=float).reshape(-1, 4)
    k = d.shape[0]
    if not per_interval:
        d = d.mean(axis=0, keepdims=True)
    y = np.column_stack([d[:, :2].max(axis=1), d[:, 2:].max(axis=1)]) / (cfg.saturation_rate * 3600.0)
    total = y.sum(axis=1)
    clearance = 2 * (cfg.amber + cfg.all_red)
    lost = clearance + 2 * cfg.startup_lost
    c_min, c_max = 2 * cfg.min_green + clearance, 2 * cfg.max_green + clearance
    cycle = np.where(total < 1, (1.5 * lost + 5) / np.maximum(1 - total, 1e-9), c_max)
    cycle = np.clip(cycle, c_min, c_max)
    share = np.divide(y, total[:, None], out=np.full(y.shape, 0.5), where=total[:, None] > 0)
    plan = repair(cfg.startup_lost + (cycle - lost)[:, None] * share, cfg)
    return plan if per_interval else np.tile(plan, (k, 1))


def random_plan(rng, cfg, k: int) -> np.ndarray:
    if cfg.variable_cycle:
        return rng.integers(cfg.min_green, cfg.max_green + 1, size=(k, 2))
    lo, hi = ns_bounds(cfg)
    ns = rng.integers(lo, hi + 1, size=k)
    return np.column_stack([ns, cfg.green_budget - ns])
