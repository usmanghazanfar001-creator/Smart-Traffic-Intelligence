"""Why do GA/PSO trail full Webster with a variable cycle? Vary search budget and number of training seeds.

Usage: python scripts/diagnose_variable.py   (appends section 9 to docs/RESULTS.md; run after run_experiments.py)
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from algorithms.fitness import Evaluator  # noqa: E402
from algorithms.ga import GAParams, run_ga  # noqa: E402
from algorithms.pso import PSOParams, run_pso  # noqa: E402
from algorithms.timing import webster_full_plan  # noqa: E402
from simulation.engine import SimConfig  # noqa: E402
from simulation.scenarios import SCENARIOS  # noqa: E402

EVAL = list(range(101, 121))
SETUPS = [("default: 620 evals, 3 train seeds", 30, 3), ("3x budget: 1820 evals, 3 train seeds", 90, 3),
          ("620 evals, 12 train seeds", 30, 12), ("1820 evals, 12 train seeds", 90, 12)]
SEARCH_SEEDS = range(5)


def main():
    cfg = SimConfig(variable_cycle=1)
    lines = ["## 9. Variable cycle: effect of search budget and training seeds (5 search seeds each)\n",
             "Training gap = search fitness minus full Webster's fitness on the same training seeds "
             "(negative: the search found a plan that looks better in training).\n",
             "| Scenario | Setup | Algorithm | Training gap s | Held-out wait s | Full Webster held-out s |",
             "|---|---|---|---|---|---|"]
    for key in ("balanced", "light", "rush_hour"):
        demand = SCENARIOS[key]["demand"]
        web = webster_full_plan(demand, cfg)
        held = Evaluator(demand, cfg, EVAL)
        web_eval = held.evaluate(web)["avg_wait"]
        for label, iters, n in SETUPS:
            train = list(range(11, 11 + n))
            web_train = Evaluator(demand, cfg, train)(web)
            for name, run, params in (("GA", run_ga, lambda s: GAParams(generations=iters, seed=s)),
                                      ("PSO", run_pso, lambda s: PSOParams(iterations=iters, seed=s))):
                gaps, waits = [], []
                for s in SEARCH_SEEDS:
                    r = run(Evaluator(demand, cfg, train), params(s))
                    gaps.append(r["best_fitness"] - web_train)
                    waits.append(held.evaluate(r["best_plan"])["avg_wait"])
                lines.append(f"| {SCENARIOS[key]['label']} | {label} | {name} | {np.mean(gaps):+.2f} | "
                             f"{np.mean(waits):.2f} | {web_eval:.2f} |")
                print(lines[-1], flush=True)
    path = ROOT / "docs" / "RESULTS.md"
    text = path.read_text(encoding="utf-8").split("## 9.")[0].rstrip()
    path.write_text(text + "\n\n" + "\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
