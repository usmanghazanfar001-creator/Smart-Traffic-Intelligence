"""Fitness = actual simulation of a candidate plan over a set of seeded arrival streams. Lower is better.

J(plan) = mean_over_seeds[ avg_wait + w_queue * avg_queue + w_unserved * 100 * unserved/arrived ]
"""
import numpy as np

from simulation.engine import generate_arrivals, simulate, validate_demand

METRIC_KEYS = ("avg_wait", "avg_queue", "max_queue", "arrived", "served", "unserved", "throughput_vph")


class Evaluator:
    def __init__(self, demand, cfg, seeds, w_queue: float = 0.0, w_unserved: float = 0.0):
        self.cfg = cfg.validate()
        self.demand = validate_demand(demand)
        if not seeds:
            raise ValueError("at least one seed is required")
        if w_queue < 0 or w_unserved < 0:
            raise ValueError("fitness weights must be non-negative")
        self.seeds = [int(s) for s in seeds]
        self.w_queue, self.w_unserved = float(w_queue), float(w_unserved)
        self.arrivals = [generate_arrivals(self.demand, cfg.duration, s) for s in self.seeds]
        self.k = self.demand.shape[0]
        self.calls = 0        # fitness evaluations requested (the search budget)
        self._cache = {}      # integer plans repeat often; results are deterministic

    def score(self, m: dict) -> float:
        frac = m["unserved"] / m["arrived"] if m["arrived"] else 0.0
        return m["avg_wait"] + self.w_queue * m["avg_queue"] + self.w_unserved * 100.0 * frac

    def evaluate(self, plan) -> dict:
        runs = [simulate(plan, a, self.cfg) for a in self.arrivals]
        out = {key: float(np.mean([r[key] for r in runs])) for key in METRIC_KEYS}
        out["fitness"] = float(np.mean([self.score(r) for r in runs]))
        out["per_seed"] = [
            {"seed": s, "fitness": self.score(r), **{key: r[key] for key in METRIC_KEYS}}
            for s, r in zip(self.seeds, runs)
        ]
        return out

    def __call__(self, plan) -> float:
        self.calls += 1
        key = np.asarray(plan, dtype=int).tobytes()
        if key not in self._cache:
            self._cache[key] = self.evaluate(plan)["fitness"]
        return self._cache[key]
