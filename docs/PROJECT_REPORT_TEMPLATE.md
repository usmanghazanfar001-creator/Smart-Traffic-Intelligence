# ML-Based Traffic Prediction and Signal Optimization Using Evolutionary Computation

**Course:** Evolutionary Computation · **Authors:** Usman Ghazanfar, Arman Butt · **Instructor:** [ ] · **Date:** [ ]

Replace bracketed text. Copy numbers only from `RESULTS.md`, `results_raw.json` or exported experiments.

## Abstract
[Problem, approach, main measured result with scenario and seeds, one limitation. 150–200 words.]

## 1. Introduction
[Why signal timing matters. Objectives: predict demand; optimise green splits with GA and PSO; compare fairly with fixed time.]

## 2. Related work
[3–5 sources you have read.]

## 3. Methodology
[Adapt METHODOLOGY.md: architecture, simulator assumptions, features and split, fitness, GA, PSO, repair, parameters, protocol.]

## 4. Data
Synthetic generator (state days and seed). [If you add real data: source, period, permission, cleaning report.]

## 5. Results (synthetic experiments)

### 5.1 Forecasting
| Approach | RF MAE | RF RMSE | RF R² | Naive MAE |
|---|---|---|---|---|
| [from RESULTS.md §1] | | | | |

### 5.2 Controllers
| Scenario | Controller | Wait (mean ± sd) | vs equal split % | vs Webster per-interval % | Queue | Throughput |
|---|---|---|---|---|---|---|
| [from RESULTS.md §2] | | | | | | |

![Convergence](convergence.png)

### 5.3 Robustness and optimality check
[RESULTS.md §3 and §4.]

### 5.4 Prediction-driven back-test
[RESULTS.md §5: report the range across windows, not only the best.]

### 5.5 Variable cycle length
[RESULTS.md §6–§8: compare against full Webster, report wins and losses.]

### 5.6 Search budget and training seeds
[RESULTS.md §9. This was an exploratory analysis run after seeing §6, using the same held-out seeds; confirm any chosen setting on new seeds.]

## 6. Discussion
- Where does optimisation help, and where does it not (balanced and light demand)?
- Do GA and PSO differ by more than seed-to-seed variation? Why might they not in four dimensions?
- How much of the gain over equal split does Webster achieve without any search? Where, if anywhere, do GA/PSO beat it?
- How do forecast errors affect the chosen plan?

## 7. Threats to validity
Synthetic data generated with regular patterns favours the forecaster; simplified uncalibrated simulator; few seeds and windows; parameters not tuned.
**Synthetic experiments are not real-world validation.** [Real-world validation: none, unless you performed it.]

## 8. Conclusion and future work
[Turning phases, offsets across intersections, multi-objective optimisation (NSGA-II), rolling-horizon re-optimisation, calibration with field counts.]

## Contributions
[Usman Ghazanfar: ] · [Arman Butt: ] · [Declare any AI assistance as your course requires.]

## References
[ ]

## Appendix: reproduction
`pip install -r requirements.txt` → `python -m pytest -q` → `python scripts/run_experiments.py`
