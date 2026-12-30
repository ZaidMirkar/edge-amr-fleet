# Results

The data behind every table and chart. The readable version is [all results](../04-results.md).

| File | Content | Written by |
|---|---|---|
| `trials.csv` | One line per finished trial of the main evaluation | `experiments.analyze` |
| `summary.csv`, `comparisons.csv`, `tables.md` | Means, paired differences with intervals | `experiments.analyze` |
| `makespan-10`, `saving-by-fleet`, `ablation`, `throughput`, `saving-under-disturbance` | Charts, as PNG and PDF | `experiments.analyze` |
| `code.sha256` | Fingerprint of the code that produced the trials | Added by hand when the evaluation was started |
| `partition-fixed.csv` | The radio split repeated after a fault was corrected | `experiments.evaluate --only partition` |
| `learning-weights.json` | The learned weights | `experiments.learn` |
| `tests.csv` | Result of each automated test | `./check.sh`, then `experiments.results` |
| `layouts.csv` | One run in each layout | `experiments.layouts` |
| `orca-study.csv` | ORCA on its own | `experiments.orca_study` |
| `learning-history.csv`, `learning-test.csv` | Training and test of the optional policy | `experiments.learn` |

Do not edit these files. `../latex/build.sh` writes the statistics, charts and test results
again from the raw data in `output/`. `layouts.csv` and `orca-study.csv` come only from their own commands.
