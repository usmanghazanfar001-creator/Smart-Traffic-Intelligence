"""Fair comparison of Fixed-Time, Webster (static and per-interval), GA and PSO.

* Search happens on `train_seeds` arrivals only.
* All final plans are scored on the same held-out `eval_seeds` arrival streams.
* GA and PSO fitness-evaluation budgets are reported; defaults make them equal.
"""
import time

import numpy as np

from .fitness import Evaluator
from .ga import GAParams, run_ga
from .pso import PSOParams, run_pso
from .timing import fixed_plan, webster_full_plan, webster_plan


def check_seeds(train_seeds, eval_seeds):
    if set(train_seeds) & set(eval_seeds):
        raise ValueError("training and evaluation seeds must not overlap")


def run_comparison(demand, cfg, train_seeds, eval_seeds, ga_params=GAParams(), pso_params=PSOParams(),
                   w_queue=0.0, w_unserved=0.0, fixed_ns=None, realized_demand=None,
                   algorithms=("ga", "pso")) -> dict:
    check_seeds(train_seeds, eval_seeds)
    ev_eval = Evaluator(demand, cfg, eval_seeds, w_queue, w_unserved)
    plans = {"Fixed-Time": fixed_plan(cfg, ev_eval.k, fixed_ns).tolist()}
    # Webster uses only the demand the optimisers also see (predicted demand in prediction mode)
    plans["Webster static"] = webster_plan(ev_eval.demand, cfg, per_interval=False).tolist()
    plans["Webster per-interval"] = webster_plan(ev_eval.demand, cfg).tolist()
    reference = "Webster per-interval"
    if cfg.variable_cycle:  # cycle length is free for everyone who can use it
        plans["Webster full static"] = webster_full_plan(ev_eval.demand, cfg, per_interval=False).tolist()
        plans["Webster full per-interval"] = webster_full_plan(ev_eval.demand, cfg).tolist()
        reference = "Webster full per-interval"
    searches, runtimes = {}, {}
    for name, runner, params in (("ga", run_ga, ga_params), ("pso", run_pso, pso_params)):
        if name not in algorithms:
            continue
        started = time.perf_counter()
        res = runner(Evaluator(demand, cfg, train_seeds, w_queue, w_unserved), params)
        runtimes[res["algorithm"]] = time.perf_counter() - started
        searches[res["algorithm"]] = res
        plans[res["algorithm"]] = res["best_plan"]

    ev_train = Evaluator(demand, cfg, train_seeds, w_queue, w_unserved)
    results = {}
    for name, plan in plans.items():
        results[name] = {"plan": plan, "train": ev_train.evaluate(plan), "eval": ev_eval.evaluate(plan),
                         "runtime_s": runtimes.get(name, 0.0)}
    base = results["Fixed-Time"]["eval"]
    for name, r in results.items():
        e = r["eval"]
        r["wait_improvement_pct"] = (
            100.0 * (base["avg_wait"] - e["avg_wait"]) / base["avg_wait"] if base["avg_wait"] else 0.0)
        diffs = [b["avg_wait"] - s["avg_wait"] for b, s in zip(base["per_seed"], e["per_seed"])]
        r["seeds_better_than_fixed"] = int(np.sum(np.array(diffs) > 1e-9))
        ref = results[reference]["eval"]
        r["vs_webster_pct"] = 100.0 * (ref["avg_wait"] - e["avg_wait"]) / ref["avg_wait"] if ref["avg_wait"] else 0.0
        r["seeds_better_than_webster"] = int(sum(
            b["avg_wait"] - s["avg_wait"] > 1e-9 for b, s in zip(ref["per_seed"], e["per_seed"])))
    out = {"results": results, "reference": reference, "searches": searches, "train_seeds": list(train_seeds),
           "eval_seeds": list(eval_seeds), "demand": ev_eval.demand.tolist(), "config": cfg.to_dict(),
           "weights": {"queue": w_queue, "unserved": w_unserved}}
    if realized_demand is not None:
        # back-test: plans chosen from predicted demand, scored under the demand actually observed
        ev_real = Evaluator(realized_demand, cfg, eval_seeds, w_queue, w_unserved)
        out["realized_demand"] = ev_real.demand.tolist()
        out["realized"] = {name: ev_real.evaluate(plan) for name, plan in plans.items()}
    return out
