"""Global-best Particle Swarm Optimisation written from scratch (minimisation).

Position x, fixed budget: K values = NS green per interval (EW = budget - NS).
Position x, variable cycle: 2K values = [ns_1, ew_1, ..., ns_K, ew_K].
v <- w*v + c1*r1*(pbest - x) + c2*r2*(gbest - x);  x <- x + v
"""
from dataclasses import asdict, dataclass

import numpy as np

from .timing import fixed_plan, ns_bounds, repair


@dataclass(frozen=True)
class PSOParams:
    particles: int = 20
    iterations: int = 30
    inertia: float = 0.72
    c1: float = 1.49
    c2: float = 1.49
    v_max_fraction: float = 0.25  # of the feasible NS range
    seed: int = 42

    def validate(self):
        if not 2 <= self.particles <= 200:
            raise ValueError("particles must be between 2 and 200")
        if not 1 <= self.iterations <= 300:
            raise ValueError("iterations must be between 1 and 300")
        if not 0 <= self.inertia <= 1.5:
            raise ValueError("inertia must be in [0, 1.5]")
        if not (0 <= self.c1 <= 4 and 0 <= self.c2 <= 4):
            raise ValueError("c1 and c2 must be in [0, 4]")
        if not 0 < self.v_max_fraction <= 1:
            raise ValueError("v_max_fraction must be in (0, 1]")
        return self


def to_plan(x, cfg) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    if cfg.variable_cycle:
        return repair(x.reshape(-1, 2), cfg)
    return repair(np.column_stack([x, cfg.green_budget - x]), cfg)


def update_particles(x, v, pbest, gbest, p: PSOParams, lo, hi, r1, r2):
    """One velocity/position update with velocity clamping and boundary absorption."""
    v_max = p.v_max_fraction * max(hi - lo, 1)
    v = p.inertia * v + p.c1 * r1 * (pbest - x) + p.c2 * r2 * (gbest - x)
    v = np.clip(v, -v_max, v_max)
    x = x + v
    outside = (x < lo) | (x > hi)
    x = np.clip(x, lo, hi)
    v = np.where(outside, 0.0, v)
    return x, v


def run_pso(evaluator, params: PSOParams = PSOParams()) -> dict:
    p = params.validate()
    cfg, k = evaluator.cfg, evaluator.k
    rng = np.random.default_rng(p.seed)
    lo, hi = (cfg.min_green, cfg.max_green) if cfg.variable_cycle else ns_bounds(cfg)
    dims = 2 * k if cfg.variable_cycle else k
    start_calls = evaluator.calls

    x = rng.uniform(lo, hi, size=(p.particles, dims))
    base = fixed_plan(cfg, k)
    x[0] = base.ravel() if cfg.variable_cycle else base[:, 0]  # same seeded baseline as the GA
    v_max = p.v_max_fraction * max(hi - lo, 1)
    v = rng.uniform(-v_max, v_max, size=x.shape)
    fit = np.array([evaluator(to_plan(xi, cfg)) for xi in x])
    pbest, pbest_fit = x.copy(), fit.copy()
    g = int(np.argmin(pbest_fit))
    gbest, gbest_fit = pbest[g].copy(), float(pbest_fit[g])
    history = []

    def log(it):
        history.append({"iteration": it, "best": gbest_fit, "mean": float(fit.mean()),
                        "evaluations": evaluator.calls - start_calls})

    log(0)
    for it in range(1, p.iterations + 1):
        r1, r2 = rng.random(x.shape), rng.random(x.shape)
        x, v = update_particles(x, v, pbest, gbest, p, lo, hi, r1, r2)
        fit = np.array([evaluator(to_plan(xi, cfg)) for xi in x])
        better = fit < pbest_fit
        pbest[better], pbest_fit[better] = x[better], fit[better]
        g = int(np.argmin(pbest_fit))
        if pbest_fit[g] < gbest_fit:
            gbest, gbest_fit = pbest[g].copy(), float(pbest_fit[g])
        log(it)

    return {"algorithm": "PSO", "best_plan": to_plan(gbest, cfg).tolist(), "best_fitness": gbest_fit,
            "history": history, "evaluations": evaluator.calls - start_calls, "params": asdict(p)}
