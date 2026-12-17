"""Simulation, optimisation and comparison runs, with persistence."""
import copy

from algorithms.compare import check_seeds, run_comparison
from algorithms.ga import GAParams
from algorithms.pso import PSOParams
from algorithms.timing import fixed_plan
from simulation.engine import SimConfig, generate_arrivals, simulate, validate_demand, validate_plan
from simulation.scenarios import SCENARIOS

from .validation import ValidationError, dataclass_from, integer, mapping, number, seeds

MAX_WORK = 120_000_000  # simulated seconds per request

DEFAULT_SETTINGS = {
    "config": SimConfig().to_dict(),
    "ga": {"population": 20, "generations": 30, "tournament_size": 3, "crossover_rate": 0.9,
           "mutation_rate": 0.25, "mutation_sigma": 6.0, "elitism": 2, "seed": 42},
    "pso": {"particles": 20, "iterations": 30, "inertia": 0.72, "c1": 1.49, "c2": 1.49,
            "v_max_fraction": 0.25, "seed": 42},
    "seeds": {"train": [11, 12, 13], "eval": [101, 102, 103, 104, 105]},
    "weights": {"queue": 0.0, "unserved": 0.0},
}


class ExperimentService:
    def __init__(self, db, data_service):
        self.db, self.data = db, data_service

    # settings
    def settings(self):
        merged = copy.deepcopy(DEFAULT_SETTINGS)
        for key, value in self.db.get_settings().items():
            if key in merged:
                merged[key].update(value)
        return merged

    def update_settings(self, payload):
        payload = mapping(payload, "settings")
        unknown = set(payload) - set(DEFAULT_SETTINGS)
        if unknown or not payload:
            raise ValidationError(f"settings keys must be among: {', '.join(DEFAULT_SETTINGS)}")
        merged = self.settings()
        for key, value in payload.items():
            merged[key].update(mapping(value, key))
        # validate the complete result before writing anything
        self._config(merged["config"])
        dataclass_from(GAParams, merged["ga"], "ga")
        dataclass_from(PSOParams, merged["pso"], "pso")
        self._seeds(merged["seeds"].get("train"), merged["seeds"].get("eval"))
        self._weights(merged["weights"])
        if set(merged["seeds"]) != {"train", "eval"}:
            raise ValidationError("seeds accepts only 'train' and 'eval'")
        for key in payload:
            self.db.set_setting(key, merged[key])
        return merged

    # parsing helpers
    @staticmethod
    def _config(data):
        return dataclass_from(SimConfig, data, "config")

    @staticmethod
    def _seeds(train, evaluate):
        train, evaluate = seeds(train, "train_seeds"), seeds(evaluate, "eval_seeds")
        try:
            check_seeds(train, evaluate)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return train, evaluate

    @staticmethod
    def _weights(data):
        data = mapping(data, "weights")
        if set(data) - {"queue", "unserved"}:
            raise ValidationError("weights accepts only 'queue' and 'unserved'")
        return number(data.get("queue", 0), "weights.queue", 0, 100), number(data.get("unserved", 0), "weights.unserved", 0, 100)

    def demand(self, spec):
        """Resolve demand into (rates, description, realized_rates_or_None, forecast_or_None)."""
        spec = mapping(spec, "demand") or {"mode": "scenario", "scenario": "shifting_peak"}
        mode = spec.get("mode", "scenario")
        if mode == "scenario":
            key = spec.get("scenario", "shifting_peak")
            if not isinstance(key, str) or key not in SCENARIOS:
                raise ValidationError(f"unknown scenario; choose from: {', '.join(SCENARIOS)}")
            return SCENARIOS[key]["demand"], f"synthetic scenario: {SCENARIOS[key]['label']}", None, None
        if mode == "custom":
            return validate_demand(spec.get("rates")).tolist(), "custom user-defined demand", None, None
        if mode == "prediction":
            fc = self.data.predict(spec.get("model_id"), spec.get("horizon", 4),
                                   spec.get("origin", "future"), spec.get("start_time"))
            kind = "back-test" if fc["mode"] == "backtest" else "future forecast"
            label = f"ML prediction ({kind}, model #{fc['model_id']}, {fc['data_source']} data)"
            realized = fc["actual"]
            return [[min(v, 3600) for v in r] for r in fc["predicted"]], label, realized, fc
        raise ValidationError("demand.mode must be 'scenario', 'custom' or 'prediction'")

    def _common(self, payload):
        s = self.settings()
        cfg = self._config({**s["config"], **mapping(payload.get("config"), "config")})
        rates, label, realized, fc = self.demand(payload.get("demand"))
        return s, cfg, rates, label, realized, fc

    @staticmethod
    def _name(payload, default):
        name = payload.get("name") or default
        if not isinstance(name, str):
            raise ValidationError("name must be text")
        return name.strip()[:100] or default

    @staticmethod
    def _metric(algorithm, split, m):
        return {"algorithm": algorithm, "split": split, **{k: m[k] for k in (
            "avg_wait", "avg_queue", "max_queue", "throughput_vph", "arrived", "served", "unserved")}}

    def simulate(self, payload):
        s, cfg, rates, label, _, fc = self._common(payload)
        seed = integer(payload.get("seed", 101), "seed", 0, 2**31 - 1)
        k = len(rates)
        if payload.get("plan") is not None:
            try:
                plan = validate_plan(payload["plan"], cfg)
            except (ValueError, TypeError) as exc:
                raise ValidationError(f"plan: {exc}") from exc
            if len(plan) not in (1, k):
                raise ValidationError(f"plan must have 1 or {k} rows")
            algorithm = "Custom plan"
        else:
            ns = payload.get("ns_green")
            if ns is not None:
                ns = integer(ns, "ns_green", cfg.min_green, cfg.max_green)
                if not cfg.min_green <= cfg.green_budget - ns <= cfg.max_green:
                    raise ValidationError("ns_green leaves East-West outside the green limits")
            plan = fixed_plan(cfg, k, ns)
            algorithm = "Fixed-Time"
        res = simulate(plan, generate_arrivals(rates, cfg.duration, seed), cfg, record=True)
        timeline = res.pop("timeline")
        out = {"plan": plan.tolist(), "seed": seed, "demand": rates, "demand_source": label,
               "config": cfg.to_dict(), "metrics": res, "forecast": fc}
        eid = self.db.add_experiment("simulation", self._name(payload, f"Simulation (seed {seed})"), label,
                                     payload, out, [self._metric(algorithm, "single seed", res)])
        return {**out, "id": eid, "timeline": timeline}

    def optimize(self, payload, algorithms, kind):
        s, cfg, rates, label, realized, fc = self._common(payload)
        train, evaluate = self._seeds(payload.get("train_seeds", s["seeds"]["train"]),
                                      payload.get("eval_seeds", s["seeds"]["eval"]))
        ga = dataclass_from(GAParams, {**s["ga"], **mapping(payload.get("ga"), "ga")}, "ga")
        pso = dataclass_from(PSOParams, {**s["pso"], **mapping(payload.get("pso"), "pso")}, "pso")
        wq, wu = self._weights({**s["weights"], **mapping(payload.get("weights"), "weights")})
        budget = (("ga" in algorithms) * ga.population * (ga.generations + 1)
                  + ("pso" in algorithms) * pso.particles * (pso.iterations + 1))
        if budget * len(train) * cfg.duration > MAX_WORK:
            raise ValidationError("run too large: reduce population/iterations, training seeds or duration")
        fixed_ns = payload.get("fixed_ns")
        if fixed_ns is not None:
            fixed_ns = integer(fixed_ns, "fixed_ns", cfg.min_green, cfg.max_green)
        out = run_comparison(rates, cfg, train, evaluate, ga, pso, wq, wu, fixed_ns, realized, algorithms)
        out.update(demand_source=label, forecast=fc)
        metrics = []
        for name, r in out["results"].items():
            metrics += [self._metric(name, "train", r["train"]), self._metric(name, "evaluation", r["eval"])]
            if "realized" in out:
                metrics.append(self._metric(name, "realized demand", out["realized"][name]))
        default = {"ga": "GA optimisation", "pso": "PSO optimisation", "comparison": "Algorithm comparison"}[kind]
        eid = self.db.add_experiment(kind, self._name(payload, default), label, payload, out, metrics)
        return {**out, "id": eid}
