"""Genetic Algorithm written from scratch (minimisation).

Chromosome: K genes pairs [ns_green, ew_green], one per interval, always kept valid by repair().
"""
from dataclasses import asdict, dataclass

import numpy as np

from .timing import fixed_plan, random_plan, repair


@dataclass(frozen=True)
class GAParams:
    population: int = 20
    generations: int = 30
    tournament_size: int = 3
    crossover_rate: float = 0.9
    mutation_rate: float = 0.25   # per-interval probability
    mutation_sigma: float = 6.0   # seconds
    elitism: int = 2
    seed: int = 42

    def validate(self):
        if not 4 <= self.population <= 200:
            raise ValueError("population must be between 4 and 200")
        if not 1 <= self.generations <= 300:
            raise ValueError("generations must be between 1 and 300")
        if not 2 <= self.tournament_size <= self.population:
            raise ValueError("tournament_size must be between 2 and the population size")
        if not (0 <= self.crossover_rate <= 1 and 0 <= self.mutation_rate <= 1):
            raise ValueError("crossover_rate and mutation_rate must be in [0, 1]")
        if not 0 < self.mutation_sigma <= 100:
            raise ValueError("mutation_sigma must be in (0, 100]")
        if not 0 <= self.elitism < self.population:
            raise ValueError("elitism must be >= 0 and smaller than the population")
        return self


def initialize(rng, cfg, k, size):
    """Random valid chromosomes; the equal split is seeded so the GA never starts blind to the baseline."""
    pop = [fixed_plan(cfg, k)]
    pop += [random_plan(rng, cfg, k) for _ in range(size - 1)]
    return pop


def tournament(rng, fitness, size):
    contenders = rng.choice(len(fitness), size=size, replace=False)
    return int(min(contenders, key=lambda i: fitness[i]))


def crossover(rng, a, b, cfg, rate):
    """Whole-arithmetic blend per interval, then repair. Returns two children."""
    if rng.random() >= rate:
        return a.copy(), b.copy()
    alpha = rng.random((a.shape[0], 1))
    c1 = alpha * a + (1 - alpha) * b
    c2 = alpha * b + (1 - alpha) * a
    return repair(c1, cfg), repair(c2, cfg)


def mutate(rng, chrom, cfg, rate, sigma):
    """Gaussian mutation, then repair. Fixed budget: shift green between phases.
    Variable cycle: perturb the two greens independently."""
    child = chrom.astype(float)
    mask = rng.random(child.shape[0]) < rate
    delta = rng.normal(0.0, sigma, child.shape[0]) * mask
    child[:, 0] += delta
    if cfg.variable_cycle:
        child[:, 1] += rng.normal(0.0, sigma, child.shape[0]) * mask
    else:
        child[:, 1] -= delta
    return repair(child, cfg)


def survivor_selection(pop, fit, offspring, off_fit, elitism):
    """Elites from the parents survive; remaining slots go to the best offspring."""
    n = len(pop)
    elites = np.argsort(fit, kind="stable")[:elitism]
    best_off = np.argsort(off_fit, kind="stable")[: n - elitism]
    new_pop = [pop[i].copy() for i in elites] + [offspring[i] for i in best_off]
    new_fit = [fit[i] for i in elites] + [off_fit[i] for i in best_off]
    return new_pop, new_fit


def run_ga(evaluator, params: GAParams = GAParams()) -> dict:
    p = params.validate()
    cfg, k = evaluator.cfg, evaluator.k
    rng = np.random.default_rng(p.seed)
    start_calls = evaluator.calls
    pop = initialize(rng, cfg, k, p.population)
    fit = [evaluator(c) for c in pop]
    best_i = int(np.argmin(fit))
    best, best_fit = pop[best_i].copy(), fit[best_i]
    history = []

    def log(gen):
        history.append({"iteration": gen, "best": best_fit, "mean": float(np.mean(fit)),
                        "evaluations": evaluator.calls - start_calls})

    log(0)
    for gen in range(1, p.generations + 1):
        offspring = []
        while len(offspring) < p.population:
            a = pop[tournament(rng, fit, p.tournament_size)]
            b = pop[tournament(rng, fit, p.tournament_size)]
            for child in crossover(rng, a, b, cfg, p.crossover_rate):
                if len(offspring) < p.population:
                    offspring.append(mutate(rng, child, cfg, p.mutation_rate, p.mutation_sigma))
        off_fit = [evaluator(c) for c in offspring]
        i = int(np.argmin(off_fit))
        if off_fit[i] < best_fit:
            best, best_fit = offspring[i].copy(), off_fit[i]
        pop, fit = survivor_selection(pop, fit, offspring, off_fit, p.elitism)
        log(gen)

    return {"algorithm": "GA", "best_plan": best.tolist(), "best_fitness": best_fit, "history": history,
            "evaluations": evaluator.calls - start_calls, "params": asdict(p)}
