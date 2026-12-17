# Presentation outline (about 12 minutes)

1. **Title**: project, course, Usman Ghazanfar and Arman Butt.
2. **Problem**: equal fixed splits waste green time when demand is uneven or shifting.
3. **Architecture**: ML predicts, GA/PSO optimise, simulator judges.
4. **Simulator**: phases, queues, assumptions, seeds.
5. **Forecasting**: features, chronological split, metrics vs weekly-naive (RESULTS §1). Say "synthetic".
6. **Encoding and constraints**: time-of-day plan, repair operator.
7. **GA**: biology, tournament, crossover, mutation, elitism.
8. **PSO**: velocity and position equations, pbest, gbest.
9. **Fairness protocol**: equal-split and Webster baselines, training vs held-out seeds, equal budgets, identical arrivals.
10. **Results**: shifting-peak plans and convergence figure (RESULTS §2).
11. **Honest findings**: GA/PSO roughly match Webster and do not consistently beat it; balanced/light demand shows no gain; GA ≈ PSO; exhaustive check (§3, §4).
12. **Live demo**: simulation replay → forecast → comparison (back-test) → export.
13. **Limitations and future work**.
14. **Questions**.

## Extension slide: variable cycle length
Full Webster vs GA/PSO (RESULTS §6–§9): where each wins, and the effect of more training seeds.

## Likely questions
- *If Webster does as well, why use GA/PSO?* In this two-phase problem there is little left to gain. Search needs only a simulator, so it extends to objectives and constraints without a closed-form rule; this project has not demonstrated an advantage on such extensions.
- *Why not exhaustive search?* One interval has 41 plans; four have 41⁴ ≈ 2.8 million (41⁸ ≈ 8 × 10¹² with a variable cycle), each needing several simulations.
- *Why is the optimised plan sometimes worse on evaluation?* It fits the noise of the training seeds when there is little to gain.
- *Does ML optimise signals?* No. It only supplies arrival rates.
- *Is this validated in reality?* No.
