# Smart Traffic Intelligence

**ML-Based Traffic Prediction and Signal Optimization Using Evolutionary Computation**
Course: Evolutionary Computation · Authors: **Usman Ghazanfar** and **Arman Butt** · Complexity: Intermediate

Random Forest **predicts** demand. A Genetic Algorithm and Particle Swarm Optimisation **optimise** signal
timings. Every fitness value comes from **running the traffic simulator**.

> All bundled data is **synthetic** and all performance figures are **simulation** results.
> Nothing here has been validated on a real intersection. There is no live sensor feed.

## Installation (Python 3.13)

```bash
cd smart-traffic-intelligence
python3.13 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1  (use: py -3.13 -m venv .venv)
pip install -r requirements.txt
python init_db.py --train          # creates SQLite DB, loads the sample data, trains a first model
python app.py                      # open http://127.0.0.1:5000
```

## Tests and experiments

```bash
python -m pytest -q
python scripts/run_experiments.py  # regenerates docs/RESULTS.md sections 1-8, results_raw.json, convergence.png (about 6 minutes here)
python scripts/diagnose_variable.py  # then appends section 9: search budget and training seeds (about 20 minutes here)
```

## Using the dashboard

1. **Dataset Management**: use the sample, generate synthetic data, or upload a CSV (`timestamp,north,south,east,west`, hourly).
2. **ML Predictions**: train, inspect MAE/RMSE/R2 against a weekly-naive reference, forecast or back-test.
3. **Traffic Simulation**: run a seeded simulation and replay it on the intersection view.
4. **GA / PSO / Algorithm Comparison**: choose a scenario, custom rates or ML prediction; run; export CSV/JSON/PNG; replay a plan.
5. **Experiment History** and **Settings**: stored runs and default parameters.

Charts use Plotly.js served from the installed `plotly` package; without it a built-in SVG renderer is used.

## API

Non-GET requests must send the header `X-Requested-With: STI`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/dashboard`, `/api/scenarios` | metrics, presets |
| GET | `/api/datasets`, `/api/datasets/<id>` | list, preview |
| POST | `/api/datasets/upload` (multipart `file`), `/api/datasets/generate` | add data |
| DELETE | `/api/datasets/<id>` | delete dataset and its models |
| GET/POST | `/api/models`, `/api/models/train`, `/api/predict` | ML |
| POST | `/api/simulate`, `/api/optimize/ga`, `/api/optimize/pso`, `/api/compare` | experiments |
| GET/DELETE | `/api/history`, `/api/history/<id>`, `/api/history/<id>/export?format=csv\|json\|png` | history |
| GET/PUT/DELETE | `/api/settings` | defaults |

```bash
curl -X POST http://127.0.0.1:5000/api/compare -H "X-Requested-With: STI" -H "Content-Type: application/json" \
  -d '{"demand":{"mode":"scenario","scenario":"ns_heavy"}}'
```

## Structure

```
app.py  init_db.py  requirements.txt  .env.example  .gitignore
simulation/   discrete-time intersection engine, demand scenarios
algorithms/   timing repair, fitness, GA, PSO, fair comparison
ml/           synthetic generator, CSV validation, features, Random Forest
database/     SQLite schema and repository
services/     validation, datasets/models, experiments, exports
routes/       pages and JSON API
templates/  static/   dashboard
data/         sample synthetic CSV (private runtime data in data/private/)
models/       trained models (models/trained/, not committed)
scripts/      reproducible experiments
tests/        pytest suite
docs/         methodology, results, report template, presentation outline
```

## Security and scope

Local, single-user academic tool: no authentication, do not expose it to a network. Clients refer to files only
by numeric id. Model files are Joblib (pickle) and only files written by the app are loaded; never copy
untrusted `.joblib` files into the model folder.

## Limitations

* Two phases only; no turning movements, pedestrians, actuated control or multiple intersections.
* The simulator is not calibrated against field data.
* Signal plans are open-loop (decided before the run). The search space is small (K=4 free variables, 8 with variable cycle), so GA and PSO perform almost identically.
* Compare GA and PSO with **Webster**, not only with the equal split. In the bundled synthetic experiments they are roughly level with per-interval Webster: large gains over equal split mostly show that the equal split is weak (see docs/RESULTS.md).
* Two modes: **fixed budget** (default; Webster split rule only) and **variable cycle** (`variable_cycle=1`; GA/PSO choose both greens, full Webster baselines added). With default search settings GA and PSO mostly trail full Webster in variable mode; see docs/RESULTS.md sections 6-9.
* ML metrics are one-hour-ahead; multi-hour forecasts are recursive and their error is not separately tabulated.
* When demand is balanced or light, optimised plans can be slightly **worse** than equal split on held-out seeds (overfitting to training seeds).
* Optimisation runs synchronously inside the request.
