from dataclasses import replace

import numpy as np
import pytest

from algorithms.fitness import Evaluator
from simulation.engine import SimConfig, generate_arrivals, simulate
from simulation.scenarios import SCENARIOS

DEMAND = [[600, 500, 200, 150], [150, 200, 500, 600]]


def test_seed_reproducible_and_distinct(cfg):
    a = generate_arrivals(DEMAND, cfg.duration, 5)
    assert np.array_equal(a, generate_arrivals(DEMAND, cfg.duration, 5))
    assert not np.array_equal(a, generate_arrivals(DEMAND, cfg.duration, 6))
    assert simulate([[30, 30]], a, cfg) == simulate([[30, 30]], a, cfg)


def test_vehicle_conservation(cfg):
    r = simulate([[40, 20], [20, 40]], generate_arrivals(DEMAND, cfg.duration, 1), cfg)
    assert r["arrived"] == r["served"] + r["unserved"]
    for d in r["per_direction"].values():
        assert d["arrived"] == d["served"] + d["remaining"]


def test_phases_never_conflict_and_transitions(cfg):
    r = simulate([[30, 30]], generate_arrivals([[900] * 4], cfg.duration, 1), cfg, record=True)
    for f in r["timeline"]:
        n, s, e, w = f["departed"]
        assert not ((n or s) and (e or w))
        if f["state"] != "green":
            assert not any(f["departed"])
    states = [f["state"] for f in r["timeline"][:70]]
    assert states == (["green"] * 30 + ["amber"] * 3 + ["all_red"] * 2) * 2


def test_hand_computed_waiting_time():
    cfg = SimConfig(duration=60, startup_lost=0, saturation_rate=1.0, amber=0, all_red=0)
    arrivals = np.zeros((60, 4), int)
    arrivals[0, 2] = 1  # east arrives at t=0, EW green starts at t=30
    r = simulate([[30, 30]], arrivals, cfg)
    assert r["total_wait"] == 30 and r["served"] == 1


def test_unserved_vehicles_count_towards_wait():
    cfg = SimConfig(duration=60)
    arrivals = np.zeros((60, 4), int)
    arrivals[59, 0] = 1  # north is red at t=59
    r = simulate([[30, 30]], arrivals, cfg)
    assert r["unserved"] == 1 and r["total_wait"] == 1


def test_zero_traffic(cfg):
    r = simulate([[30, 30]], generate_arrivals(SCENARIOS["zero"]["demand"], cfg.duration, 1), cfg)
    assert r["arrived"] == r["served"] == r["max_queue"] == 0 and r["avg_wait"] == 0


def test_uneven_traffic_rewards_matching_split(cfg):
    ev = Evaluator([[900, 800, 40, 20]], replace(cfg, duration=900), [1, 2])
    assert ev([[48, 12]]) < ev([[12, 48]])


def test_fitness_comes_from_simulation(cfg):
    ev = Evaluator(DEMAND, cfg, [1, 2], w_queue=0.5, w_unserved=0.2)
    plan = [[35, 25], [25, 35]]
    runs = [simulate(plan, generate_arrivals(DEMAND, cfg.duration, s), cfg) for s in (1, 2)]
    expected = np.mean([r["avg_wait"] + 0.5 * r["avg_queue"] + 20 * r["unserved"] / r["arrived"] for r in runs])
    assert ev(plan) == pytest.approx(expected)
    assert ev(plan) == pytest.approx(expected) and ev.calls == 2  # cached calls still count


@pytest.mark.parametrize("plan", [[[5, 55]], [[30, 31]], [[30.5, 29.5]], [[60, 0]]])
def test_invalid_plans_rejected(cfg, plan):
    with pytest.raises(ValueError):
        simulate(plan, np.zeros((cfg.duration, 4), int), cfg)


@pytest.mark.parametrize("demand", [[[1, 2, 3]], [[-1, 0, 0, 0]], [[float("nan")] * 4], []])
def test_invalid_demand_rejected(demand):
    with pytest.raises(ValueError):
        generate_arrivals(demand, 100, 1)


@pytest.mark.parametrize("kw", [{"green_budget": 150}, {"min_green": 40, "max_green": 20}, {"duration": 1},
                                {"saturation_rate": 0}, {"amber": -1}])
def test_invalid_config_rejected(kw):
    with pytest.raises(ValueError):
        SimConfig(**kw).validate()
