import numpy as np
import pytest

from algorithms import ga, pso
from algorithms.compare import run_comparison
from algorithms.fitness import Evaluator
from algorithms.timing import fixed_plan, ns_bounds, repair, webster_full_plan, webster_plan
from simulation.engine import SimConfig, validate_plan
from simulation.scenarios import SCENARIOS

CONFIGS = [SimConfig(duration=300), SimConfig(duration=300, green_budget=45, min_green=12, max_green=31),
           SimConfig(duration=300, green_budget=40, min_green=20, max_green=20),
           SimConfig(duration=300, variable_cycle=1)]
G = ga.GAParams(population=8, generations=5)
P = pso.PSOParams(particles=8, iterations=5)


@pytest.mark.parametrize("cfg", CONFIGS)
def test_repair_always_valid(cfg):
    rng = np.random.default_rng(0)
    genes = rng.normal(0, 500, (500, 2))
    genes[:3] = [[np.nan, 1], [np.inf, -np.inf], [0, 0]]
    validate_plan(repair(genes, cfg), cfg)


def test_repair_keeps_valid_plans(cfg):
    assert repair([[42, 18]], cfg).tolist() == [[42, 18]]


@pytest.mark.parametrize("cfg", CONFIGS)
def test_ga_operators_valid(cfg):
    rng = np.random.default_rng(1)
    pop = ga.initialize(rng, cfg, 4, 10)
    assert len(pop) == 10
    for p in pop:
        validate_plan(p, cfg)
    for _ in range(100):
        a, b = ga.crossover(rng, pop[1], pop[2], cfg, 1.0)
        for child in (a, b, ga.mutate(rng, a, cfg, 1.0, 50)):
            validate_plan(child, cfg)


def test_tournament_picks_best_of_full_field():
    assert ga.tournament(np.random.default_rng(0), [5.0, 1.0, 3.0], 3) == 1


def test_crossover_and_mutation_can_be_disabled(cfg):
    rng = np.random.default_rng(0)
    a, b = fixed_plan(cfg, 3, 20), fixed_plan(cfg, 3, 40)
    c1, c2 = ga.crossover(rng, a, b, cfg, 0.0)
    assert np.array_equal(c1, a) and np.array_equal(c2, b)
    assert np.array_equal(ga.mutate(rng, a, cfg, 0.0, 5), a)


def test_survivor_selection_keeps_elites():
    pop = [np.array([i]) for i in range(4)]
    off = [np.array([i]) for i in range(10, 14)]
    new, fit = ga.survivor_selection(pop, [4, 1, 3, 2], off, [9, 8, 7, 6], 2)
    assert [int(x[0]) for x in new] == [1, 3, 13, 12] and fit == [1, 2, 6, 7]


def test_pso_update_equation():
    p = pso.PSOParams(inertia=0.5, c1=1.0, c2=2.0, v_max_fraction=1.0)
    x, v = pso.update_particles(np.array([[20.0]]), np.array([[2.0]]), np.array([[24.0]]), np.array([30.0]),
                                p, 10, 50, np.array([[0.5]]), np.array([[0.25]]))
    assert v[0, 0] == pytest.approx(0.5 * 2 + 0.5 * 4 + 2 * 0.25 * 10)
    assert x[0, 0] == pytest.approx(28.0)


def test_pso_bounds_and_velocity_clamp():
    p = pso.PSOParams(v_max_fraction=0.25)
    x, v = pso.update_particles(np.array([49.0, 30.0]), np.array([100.0, -100.0]), np.array([50.0, 10.0]),
                                np.array([50.0, 10.0]), p, 10, 50, np.ones(2), np.ones(2))
    assert x.tolist() == [50.0, 20.0] and v.tolist() == [0.0, -10.0]


@pytest.mark.parametrize("scenario", ["zero", "uneven", "shifting_peak"])
@pytest.mark.parametrize("cfg", CONFIGS)
def test_searches_valid_reproducible_monotone(cfg, scenario):
    demand = SCENARIOS[scenario]["demand"]
    for run, params in ((ga.run_ga, G), (pso.run_pso, P)):
        a = run(Evaluator(demand, cfg, [1]), params)
        b = run(Evaluator(demand, cfg, [1]), params)
        assert a["best_plan"] == b["best_plan"] and a["history"] == b["history"]
        validate_plan(a["best_plan"], cfg)
        best = [h["best"] for h in a["history"]]
        assert all(x >= y for x, y in zip(best, best[1:]))
        assert a["evaluations"] == 8 * 6
        ev = Evaluator(demand, cfg, [1])
        assert ev(a["best_plan"]) == pytest.approx(a["best_fitness"])
        assert a["best_fitness"] <= ev(fixed_plan(cfg, ev.k))  # baseline is in the initial population


def test_search_matches_exhaustive_optimum_for_single_interval(cfg):
    ev = Evaluator([[700, 650, 200, 180]], cfg, [1, 2])
    lo, hi = ns_bounds(cfg)
    optimum = min(ev([[n, cfg.green_budget - n]]) for n in range(lo, hi + 1))
    for run, params in ((ga.run_ga, ga.GAParams(population=16, generations=15)),
                        (pso.run_pso, pso.PSOParams(particles=16, iterations=15))):
        assert run(Evaluator(ev.demand, cfg, [1, 2]), params)["best_fitness"] <= optimum * 1.02


def test_comparison_is_fair_and_reproducible(cfg):
    args = (SCENARIOS["shifting_peak"]["demand"], cfg, [1, 2], [10, 11], G, P)
    a, b = run_comparison(*args), run_comparison(*args)
    for name in ("Fixed-Time", "GA", "PSO"):
        assert a["results"][name]["eval"] == b["results"][name]["eval"]
    arrived = {n: [s["arrived"] for s in r["eval"]["per_seed"]] for n, r in a["results"].items()}
    assert len(arrived) == 5 and all(v == arrived["Fixed-Time"] for v in arrived.values())
    assert a["searches"]["GA"]["evaluations"] == a["searches"]["PSO"]["evaluations"]


def test_overlapping_seeds_rejected(cfg):
    with pytest.raises(ValueError):
        run_comparison([[100] * 4], cfg, [1], [1], G, P)


@pytest.mark.parametrize("params", [ga.GAParams(population=2), ga.GAParams(elitism=20),
                                    pso.PSOParams(particles=1), pso.PSOParams(inertia=3)])
def test_bad_parameters(params):
    with pytest.raises(ValueError):
        params.validate()


def test_webster_hand_computed(cfg):
    # y = 600/1800 and 300/1800 -> share 2/3; ns = 2 + 56 * 2/3 = 39.33
    assert webster_plan([[600, 500, 300, 100]], cfg).tolist() == [[39, 21]]


def test_webster_static_and_per_interval(cfg):
    demand = SCENARIOS["shifting_peak"]["demand"]
    per = webster_plan(demand, cfg)
    static = webster_plan(demand, cfg, per_interval=False)
    assert per[0, 0] > 30 > per[-1, 0]
    assert len(static) == 4 and len({tuple(r) for r in static}) == 1


@pytest.mark.parametrize("cfg", CONFIGS)
@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_webster_always_valid(cfg, scenario):
    for per in (True, False):
        validate_plan(webster_plan(SCENARIOS[scenario]["demand"], cfg, per), cfg)


VAR = SimConfig(duration=300, variable_cycle=1)


def test_variable_cycle_repair_clips_each_green():
    assert repair([[100, 3], [22.6, 33.2]], VAR).tolist() == [[50, 10], [23, 33]]


def test_full_webster_hand_computed():
    # y = 1/3, 1/6, Y = .5, L = 14, C0 = (21+5)/.5 = 52, effective 38 -> 2+25.33, 2+12.67
    assert webster_full_plan([[600, 500, 300, 100]], VAR).tolist() == [[27, 15]]


def test_full_webster_extremes():
    assert webster_full_plan([[0] * 4], VAR).tolist() == [[10, 10]]
    assert webster_full_plan([[1800] * 4], VAR).tolist() == [[50, 50]]
    with pytest.raises(ValueError):
        webster_full_plan([[100] * 4], SimConfig())


def test_searches_use_the_cycle_freedom():
    for run, params in ((ga.run_ga, G), (pso.run_pso, P)):
        plan = np.array(run(Evaluator(SCENARIOS["light"]["demand"], VAR, [1]), params)["best_plan"])
        assert np.any(plan.sum(axis=1) != VAR.green_budget)


def test_variable_comparison_has_full_webster():
    out = run_comparison(SCENARIOS["shifting_peak"]["demand"], VAR, [1], [2, 3], G, P)
    assert out["reference"] == "Webster full per-interval" and len(out["results"]) == 7


def test_fixed_mode_still_enforces_budget():
    with pytest.raises(ValueError):
        validate_plan([[20, 20]], SimConfig())
    validate_plan([[20, 20]], VAR)
    with pytest.raises(ValueError):
        SimConfig(variable_cycle=2).validate()
