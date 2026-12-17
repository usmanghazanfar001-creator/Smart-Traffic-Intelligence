# Methodology

## 1. Architecture

```mermaid
flowchart LR
  CSV[CSV upload or synthetic generator] --> V[Validation and cleaning] --> F[Lag and rolling features] --> RF[Random Forest]
  RF -->|predicted demand| D[Demand: K intervals x 4 approaches]
  S[Scenario / custom rates] --> D
  D --> A[Seeded Poisson arrivals]
  A --> SIM[Intersection simulator]
  GA[Genetic Algorithm] <-->|plan / fitness| SIM
  PSO[Particle Swarm] <-->|plan / fitness| SIM
  FT[Fixed-Time] --> SIM
  SIM --> DB[(SQLite)] --> UI[Flask API and dashboard]
```

## 2. Simulation model and assumptions

| Item | Assumption (default) |
|---|---|
| Time step | 1 s; horizon 1800 s |
| Arrivals | independent Poisson per approach, piecewise-constant rate over K equal intervals |
| Discharge | FIFO, 0.5 veh/s per approach during green after 2 s start-up lost time |
| Cycle | NS green, amber 3 s, all-red 2 s, EW green, amber, all-red |
| Green budget | g_NS + g_EW = 60 s, each in [10, 50] s, whole seconds |
| Amber | no departures (conservative) |
| Plan changes | latched at the start of a cycle |
| Initial state | empty queues, NS green |
| Waiting time | departure time − arrival time; vehicles still queued contribute T − arrival |
| Throughput | departures × 3600 / T |

Omitted: turning conflicts, pedestrians, lane changing, spillback, acceleration, driver variation.
In prediction mode each forecast **hour** supplies the arrival **rate** for one interval; the horizon is a
compressed representation, not a 4-hour simulation (unless you set duration to 14400 s).

## 3. Machine learning

* Target: next-hour counts of N, S, E, W (multi-output Random Forest regression).
* Features: hour, day of week, weekend flag, sin/cos hour; lags 1, 2, 3, 24, 168 h; mean and standard deviation of the previous 3 and 24 h. All use strictly earlier rows.
* Cleaning: sort, deduplicate, re-index hourly, forward-fill gaps up to 3 h (past values only). Imputed rows are never targets; longer gaps stay missing.
* Split: first 80 % of usable rows train, last 20 % test. No shuffling. No hyper-parameter search on the test set.
* Metrics: MAE = mean|y−ŷ|, RMSE = √mean(y−ŷ)², R² = 1 − SSres/SStot (averaged over approaches). Reference: same hour one week earlier.
* Multi-hour forecasts feed predictions back as lags (recursive).

## 4. Optimisation problem

Decision: NS green g_k for each interval k = 1..K (EW = G − g_k).

Fitness (minimise), averaged over training seeds s:

J(g) = mean_s [ W_s(g) + w_q · Q_s(g) + w_u · 100 · U_s(g)/A_s ]

W average wait (s), Q average total queue, U unserved vehicles, A arrivals. Default w_q = w_u = 0, i.e. pure
average waiting time; queue and throughput are monitored. Predictions only set the arrival rates; the score
always comes from simulation.

With two phases and a fixed budget, one plan has a single degree of freedom. Splitting the horizon into K
intervals gives K variables that interact through carried-over queues.

### Baselines

* **Fixed-Time:** equal split (or `fixed_ns`).
* **Webster static:** one split from the mean demand of the horizon.
* **Webster per-interval:** one split per interval, using the same demand information as GA and PSO.

Webster split rule: y_p = max approach flow in phase p / saturation flow; g_p = L + (G − 2L)·y_p/(y_NS + y_EW),
L = start-up lost time, then repair. Webster's optimum cycle length formula is **not** applied: the budget G is
shared by all controllers. Webster needs no simulation runs; GA and PSO use 620 evaluations each and are not
seeded with the Webster plan.

### Variable-cycle mode

With `variable_cycle=1` each interval's two greens are free in [g_min, g_max]: 2K variables. Repair clips and
rounds each gene. GA mutation perturbs both greens independently; PSO positions have 2K dimensions.
Evaluation and the baseline seeding are unchanged.

Full Webster: L = 2(start-up lost + amber + all-red); C0 = (1.5L + 5)/(1 − Y), Y = y_NS + y_EW;
g_p = (C0 − L)·y_p/Y + start-up lost. C0 is limited to the feasible cycle range (Y ≥ 1 uses the maximum) and
each green is clipped to its limits. It is a steady-state formula and does not carry queues between intervals.

## 5. Constraint handling (repair)

For genes (a, b): ns = a + (G − a − b)/2 (orthogonal projection onto the budget line), clip to
[max(gmin, G−gmax), min(gmax, G−gmin)], round, ew = G − ns. Non-finite genes become G/2. Every candidate is
therefore feasible and no penalty term is needed.

## 6. Genetic Algorithm

**Biological inspiration:** natural selection. Individuals compete, fitter ones reproduce, offspring inherit
mixed traits with random variation.

* **Representation:** chromosome = K × 2 integer matrix [ns, ew].
* **Initialisation:** equal split plus uniformly random feasible plans.
* **Selection:** tournament of size t (pick t distinct individuals, keep the best). Larger t means more pressure.
* **Crossover (rate pc):** per interval α~U(0,1): c1 = αa + (1−α)b, c2 = αb + (1−α)a, then repair.
* **Mutation:** each interval with probability pm: δ~N(0,σ²); ns += δ, ew −= δ; repair.
* **Elitism / survivor selection:** the e best parents survive; the remaining N−e places go to the best offspring.

```
P <- initialise(N); evaluate(P)
for gen in 1..Gmax:
    O <- {}
    while |O| < N:
        a, b <- tournament(P), tournament(P)
        c1, c2 <- crossover(a, b)
        O <- O + repair(mutate(c1)), repair(mutate(c2))     # truncate to N
    evaluate(O)
    P <- best e of P  +  best N-e of O
    record best-so-far and mean fitness
return best-so-far
```

## 7. Particle Swarm Optimisation

**Biological inspiration:** flocking and schooling; each member uses its own memory and the group's knowledge.

* Position x_i ∈ R^K (NS greens), velocity v_i, personal best p_i, global best g.
* v ← w·v + c1·r1⊙(p − x) + c2·r2⊙(g − x), with r1, r2 ~ U(0,1)^K
* |v| clamped to v_max = fraction × feasible range; x ← x + v; clamp to bounds and zero the velocity on a hit.
* Fitness is computed on the repaired, rounded plan.

```
initialise x (including equal split), v; p <- x; g <- argmin f(p)
for it in 1..I:
    update v, x (above)
    f <- fitness(repair(x))
    update p where improved; update g
    record g's fitness and swarm mean
return repair(g)
```

## 8. Parameter selection

| Parameter | Default | Rationale |
|---|---|---|
| Population / particles | 20 | enough diversity for 4 variables at low runtime |
| Generations / iterations | 30 | observed curves flatten before the end |
| Tournament size, pc, pm, σ, elites | 3, 0.9, 0.25, 6 s, 2 | moderate pressure; about one mutated interval per child |
| w, c1, c2 | 0.72, 1.49, 1.49 | widely used constriction-equivalent values (Clerc & Kennedy, 2002) |
| v_max | 25 % of range | prevents bound-to-bound jumps |

These were set a priori and not tuned systematically.

## 9. Fair experimental comparison

0. Per-interval Webster is the reference for judging whether evolutionary search adds value.
1. Arrival streams depend only on demand, duration and seed: all controllers face identical vehicles.
2. Search uses training seeds {11,12,13}; reporting uses disjoint seeds {101..105}.
3. GA and PSO each get N(I+1) = 620 fitness requests (cache hits included).
4. Both are seeded with the baseline plan, so training fitness is never worse than Fixed-Time. No such guarantee holds on evaluation seeds.
5. Report spread across evaluation seeds and across algorithm seeds. Five seeds do not justify strong significance claims.
6. Back-tests optimise on predictions and score on recorded counts from the unseen test period.

## References

* Holland, J. H. (1975). *Adaptation in Natural and Artificial Systems.*
* Kennedy, J. & Eberhart, R. (1995). Particle swarm optimization. *Proc. IEEE ICNN.*
* Clerc, M. & Kennedy, J. (2002). The particle swarm. *IEEE Trans. Evol. Comput.* 6(1).
* Breiman, L. (2001). Random forests. *Machine Learning* 45.
* Webster, F. V. (1958). *Traffic Signal Settings.* Road Research Technical Paper 39.

Verify these against the original publications before citing them.
