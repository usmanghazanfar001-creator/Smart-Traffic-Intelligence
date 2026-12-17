# Implementation plan

1. `simulation/`: seeded discrete-time (1 s) four-way intersection, two phases, amber/all-red.
2. `algorithms/`: timing repair, simulation-based fitness, GA and PSO from scratch, fixed-time baseline, fair comparison.
3. `ml/`: synthetic generator, CSV validation, leakage-free features, Random Forest, Joblib persistence.
4. `database/`, `services/`, `routes/`: SQLite, validation, REST API.
5. `templates/`, `static/`: nine dashboard pages.
6. `tests/`, `scripts/`, `docs/`: tests, reproducible experiments, report and presentation material.

## Key design decision
With two phases and a fixed green budget, a single timing plan has only one free variable, which makes
evolutionary search trivial. The chromosome is therefore a **time-of-day plan**: the horizon is divided
into K intervals (default 4) and each interval gets its own NS/EW split (K free variables, coupled through
queues carried from one interval to the next).

## Fairness
Baselines are equal-split Fixed-Time and Webster (static and per-interval). Optimisation uses *training seeds*; Fixed-Time, GA and PSO are then evaluated on identical *held-out
evaluation seeds*. GA and PSO receive the same number of fitness evaluations.
