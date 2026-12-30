# Phase 11: Experiments

> **Status: running.** The main evaluation and the training of the learned policy are not finished. The PDF report and the
> result tables say how many trials they contain.

## 1. What this phase delivers

A comparison of five methods on identical seeds, the statistics and charts for it, a central planner as a strong baseline, and
the optional learned policy.

## 2. Design

| Part | Conditions | Methods | Seeds | Trials |
|---|---|---|---|---|
| Nominal | 3, 5 and 10 robots | All five | 1-30 | 450 |
| Disturbances, 10 robots | Blocked aisles; 10, 30 and 50% loss; partition; robot failure; low battery | Proposed, stop-and-wait | 1-10 | 140 |
| Coordinator failure | 10 robots | Central planner | 1-10 | 10 |
| Large fleet | 20 robots | Proposed, stop-and-wait, central planner | 1-8 | 24 |

Together 624 trials with six jobs per robot. Seeds decide the starts, jobs, faults and noise. They never depend on the method.

## 3. Rules

- Trials are compared in pairs with the same seed. The saving is the mean of the savings per seed, with a 95% bootstrap interval
  and a Wilcoxon signed-rank test. The p values are not corrected for the number of comparisons.
- A trial that needs more than 1,200 s counts as not finished, enters with 1,200 s and is never dropped.
- No contact observed does not mean no risk. The report gives the rule-of-three bound.
- Settings were chosen on seeds from 101. The learned policy uses seeds from 201.

## 4. The central planner (B1)

One coordinator knows the reported state of all robots, assigns jobs and plans the routes one after another against shared
reservations. Robots keep their shield, claims and deadlock recovery, so the comparison isolates who decides. It went through
several versions (E11.1). It is not the best possible central system.

## 5. The learned policy

Seven weights adjust claim scores and two planning weights. The cross-entropy method draws 12 candidates per generation, keeps
the best 4 and repeats this 5 times. A contact makes a candidate useless. All zeros give the classical method.

## 6. File by file

| File | Purpose and details |
|---|---|
| `experiments/evaluate.py` | The plan above. Appends each finished trial to `output/evaluation/trials.csv` and can be continued |
| `experiments/trial.py` | One trial and its measures, including cells held by two robots |
| `experiments/analyze.py` | Tables and charts in `documentation/results/` |
| `experiments/latex.py` | Numbers and tables for the LaTeX documents |
| `experiments/latex_docs.py` | Turns the Markdown documents into chapters of the PDF report |
| `experiments/learn.py` | Training and test of the learned policy |
| `experiments/layouts.py` | Builds every layout in `configs/layouts`, checks that all lanes are connected and runs a fleet in it. Writes `documentation/results/layouts.csv` |
| `experiments/operator_stress.py` | Random operator actions, to look for unsafe situations |
| `experiments/parallel.py` | Spreads trials over processor cores |
| `backend/simulation/central.py` | The central planner |
| `backend/learning/policy.py` | The learned policy, switched off by default |
| `backend/learning/__init__.py` | Package description only |
| `tests/test_learning.py` | All zeros change nothing; the policy stays within its bounds |

## 7. Known limits

- While the evaluation runs, trials still in progress are missing. These tend to be slow ones, so early numbers may look slightly
  too good.
- The methods were compared on one map. Other layouts have one run each, with the proposed method only. The proposed method was tuned more than stop-and-wait.
- Operator actions such as repairing a robot are not part of the evaluation.

## 8. How to run

```bash
python -m experiments.evaluate            # several hours; continues after a stop
python -m experiments.learn train && python -m experiments.learn test
documentation/latex/build.sh              # tables, charts, paper and report
```
