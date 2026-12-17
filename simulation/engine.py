"""Discrete-time (1 s step) simulation of a four-way, two-phase signalised intersection.

Assumptions (see docs/METHODOLOGY.md):
* Arrivals are Poisson, independent per approach, with piecewise-constant rates (one set per interval).
* Arrivals depend only on (demand, duration, seed), never on the signal plan (common random numbers).
* Vehicles are discharged FIFO at a constant saturation rate while their phase is green.
* Each green starts with a start-up lost time; nothing departs during amber or all-red.
* No turning conflicts, pedestrians, lane changing or downstream blocking.
* With variable_cycle=1 each phase green is free within its limits, so the cycle length varies by interval.
* A phase plan is latched at the start of each signal cycle.
"""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass

import numpy as np

DIRECTIONS = ("north", "south", "east", "west")
PHASE_OF = (0, 0, 1, 1)  # N,S -> phase 0 (NS green); E,W -> phase 1 (EW green)


@dataclass(frozen=True)
class SimConfig:
    duration: int = 1800
    green_budget: int = 60      # total green seconds per cycle, shared by NS and EW
    min_green: int = 10
    max_green: int = 50
    amber: int = 3
    all_red: int = 2
    saturation_rate: float = 0.5  # vehicles / second / approach while green
    startup_lost: int = 2
    variable_cycle: int = 0     # 0: ns+ew = green_budget; 1: the optimisers also choose the cycle length

    def validate(self) -> "SimConfig":
        ints = ("duration", "green_budget", "min_green", "max_green", "amber", "all_red", "startup_lost", "variable_cycle")
        for name in ints:
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
                raise ValueError(f"{name} must be an integer")
        if self.variable_cycle not in (0, 1):
            raise ValueError("variable_cycle must be 0 or 1")
        if not 60 <= self.duration <= 14400:
            raise ValueError("duration must be between 60 and 14400 seconds")
        if not 1 <= self.min_green <= self.max_green <= 300:
            raise ValueError("green limits must satisfy 1 <= min_green <= max_green <= 300")
        if not 2 * self.min_green <= self.green_budget <= 2 * self.max_green:
            raise ValueError("green_budget must lie between 2*min_green and 2*max_green")
        if not (0 <= self.amber <= 10 and 0 <= self.all_red <= 10):
            raise ValueError("amber and all_red must be between 0 and 10 seconds")
        if not 0.05 <= float(self.saturation_rate) <= 2.0:
            raise ValueError("saturation_rate must be between 0.05 and 2 vehicles/second")
        if not 0 <= self.startup_lost < self.min_green:
            raise ValueError("startup_lost must be >= 0 and smaller than min_green")
        return self

    @property
    def cycle_length(self) -> int:
        return self.green_budget + 2 * (self.amber + self.all_red)

    def to_dict(self) -> dict:
        return asdict(self)


def validate_demand(demand) -> np.ndarray:
    """Demand is a (K, 4) array of arrival rates in vehicles/hour, order N,S,E,W."""
    try:
        arr = np.asarray(demand, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("demand must be numeric") from exc
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2 or arr.shape[1] != 4 or not 1 <= arr.shape[0] <= 24:
        raise ValueError("demand must have 1-24 rows of 4 rates (north, south, east, west)")
    if not np.all(np.isfinite(arr)) or np.any(arr < 0) or np.any(arr > 3600):
        raise ValueError("arrival rates must be finite and between 0 and 3600 vehicles/hour")
    return arr


def interval_index(t: int, duration: int, k: int) -> int:
    return min(t * k // duration, k - 1)


def generate_arrivals(demand, duration: int, seed: int) -> np.ndarray:
    """Return a (duration, 4) integer array of arrivals per second."""
    rates = validate_demand(demand) / 3600.0
    k = rates.shape[0]
    idx = np.minimum(np.arange(duration) * k // duration, k - 1)
    return np.random.default_rng(seed).poisson(rates[idx])


def validate_plan(plan, cfg: SimConfig) -> np.ndarray:
    arr = np.asarray(plan)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2 or arr.shape[1] != 2 or arr.shape[0] < 1:
        raise ValueError("plan must have rows of [ns_green, ew_green]")
    arr = arr.astype(float)
    if not np.all(arr == np.round(arr)):
        raise ValueError("green times must be whole seconds")
    if np.any(arr < cfg.min_green) or np.any(arr > cfg.max_green):
        raise ValueError("green times violate the minimum/maximum green limits")
    if not cfg.variable_cycle and np.any(arr.sum(axis=1) != cfg.green_budget):
        raise ValueError("each [ns, ew] pair must sum to the green budget")
    return arr.astype(int)


def simulate(plan, arrivals: np.ndarray, cfg: SimConfig, record: bool = False) -> dict:
    """Run one simulation. `plan` rows apply to equal-length slices of the horizon."""
    cfg.validate()
    plan = validate_plan(plan, cfg)
    arrivals = np.asarray(arrivals)
    if arrivals.shape != (cfg.duration, 4) or np.any(arrivals < 0):
        raise ValueError("arrivals must be a non-negative (duration, 4) array")
    arr = arrivals.astype(int).tolist()
    plan_rows = plan.tolist()
    k, T, sat = len(plan_rows), cfg.duration, float(cfg.saturation_rate)

    queues = [deque() for _ in range(4)]  # arrival times, FIFO
    credit = [0.0] * 4
    arrived, served = [0] * 4, [0] * 4
    wait = [0] * 4
    queue_sum = [0] * 4
    max_queue = [0] * 4
    timeline = []

    # signal state machine: stages are (phase, kind, length)
    def build_cycle(t):
        g = plan_rows[interval_index(t, T, k)]
        stages = []
        for p in (0, 1):
            for kind, length in (("green", g[p]), ("amber", cfg.amber), ("all_red", cfg.all_red)):
                if length > 0:
                    stages.append((p, kind, length))
        return stages

    stages, s, elapsed = build_cycle(0), 0, 0
    for t in range(T):
        phase, kind, length = stages[s]
        departed = [0] * 4
        for d in range(4):
            q = queues[d]
            n = arr[t][d]
            if n:
                arrived[d] += n
                q.extend([t] * n)
            if kind == "green" and PHASE_OF[d] == phase and elapsed >= cfg.startup_lost:
                credit[d] += sat
                while credit[d] >= 1.0 - 1e-9 and q:
                    wait[d] += t - q.popleft()
                    served[d] += 1
                    departed[d] += 1
                    credit[d] -= 1.0
                if not q:  # unused capacity cannot be banked
                    credit[d] = min(credit[d], 1.0)
            else:
                credit[d] = 0.0
            ql = len(q)
            queue_sum[d] += ql
            if ql > max_queue[d]:
                max_queue[d] = ql
        if record:
            timeline.append({
                "t": t, "phase": "NS" if phase == 0 else "EW", "state": kind,
                "remaining": length - elapsed, "queues": [len(q) for q in queues],
                "departed": departed, "interval": interval_index(t, T, k),
            })
        elapsed += 1
        if elapsed >= length:
            s, elapsed = s + 1, 0
            if s >= len(stages):
                stages, s = build_cycle(min(t + 1, T - 1)), 0

    # vehicles still queued contribute the waiting accumulated so far (prevents starvation gaming)
    for d in range(4):
        wait[d] += sum(T - a for a in queues[d])

    total_arr, total_served, total_wait = sum(arrived), sum(served), sum(wait)
    result = {
        "avg_wait": total_wait / total_arr if total_arr else 0.0,
        "total_wait": total_wait,
        "avg_queue": sum(queue_sum) / T,
        "max_queue": max(max_queue),
        "arrived": total_arr,
        "served": total_served,
        "unserved": total_arr - total_served,
        "throughput_vph": total_served * 3600.0 / T,
        "per_direction": {
            name: {
                "arrived": arrived[i], "served": served[i], "remaining": len(queues[i]),
                "avg_wait": wait[i] / arrived[i] if arrived[i] else 0.0,
                "avg_queue": queue_sum[i] / T, "max_queue": max_queue[i],
            } for i, name in enumerate(DIRECTIONS)
        },
    }
    if record:
        result["timeline"] = timeline
    return result
