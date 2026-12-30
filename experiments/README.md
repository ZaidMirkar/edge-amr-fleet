# Experiments

[Install the project](../documentation/00-getting-started.md) first. Then open a terminal in the project's main folder and activate the environment:
`. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`. All results are from simulation. Raw data goes to `output/`;
the tables and charts used in the documents are in [`documentation/results`](../documentation/results/tables.md).

**Start with** `python -m experiments.layouts small`. It takes about half a minute.

| Command | Question | Duration |
|---|---|---|
| `python -m experiments.evaluate` | Main evaluation: proposed method against the baselines, same seeds for all | Hours; continues after a stop. `--list` shows progress |
| `python -m experiments.analyze` | Statistics, tables and charts from it | Seconds |
| `python -m experiments.results` | Writes [all results](../documentation/04-results.md) from the data | Seconds |
| `python -m experiments.learn train`, then `test` | Does the learned policy help? | Hours |
| `python -m experiments.layouts` | Does the fleet work in every [warehouse layout](../configs/README.md)? | Minutes |
| `python -m experiments.operator_stress` | Do random operator actions cause contacts? | Minutes |
| `python -m experiments.stress` | Random destinations without a break | Minutes |
| `python -m experiments.tune` | Settings, on seeds never used for the evaluation | Long |
| `python -m experiments.ideal` | How fast without any traffic? | Minutes |
| `python -m experiments.orca_study` | Why ORCA is not used in aisles | Seconds |
| `python -m experiments.planner_speed`, `udp_latency`, `localization_accuracy`, `motion_times` | Single measurements | Short |

`trial.py` runs one trial, `parallel.py` spreads trials over the cores, `latex.py` and `latex_docs.py` write the LaTeX files.

Seeds of the comparisons: 1 to 30 evaluation, 101 and up tuning, 201 and up learning, 301 to 306 selection, 401 to 420 test of the policy, 501 and up
operator stress. These groups do not overlap. The single measurements (localization, motion times, layouts) use their own small numbers; no
setting was chosen with the evaluation's workloads.
