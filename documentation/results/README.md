# Results

The data behind every table and chart. The readable version is [all results](../04-results.md).

| File | Content | Written by |
|---|---|---|
| `trials.csv` | One line per finished trial of the main evaluation | `experiments.analyze` |
| `summary.csv`, `comparisons.csv`, `tables.md` | Means, paired differences with intervals | `experiments.analyze` |
| `makespan-10`, `saving-by-fleet`, `ablation`, `throughput` | Charts, as PNG and PDF | `experiments.analyze` |
| `code.sha256` | Fingerprint of the code that produced the trials | `experiments.evaluate` run |
| `tests.csv` | Result of each automated test | `./check.sh`, then `experiments.results` |
| `layouts.csv` | One run in each layout | `experiments.layouts` |
| `orca-study.csv` | ORCA on its own | `experiments.orca_study` |
| `learning-history.csv` | Training of the optional policy | `experiments.learn` |

Do not edit these files. `../latex/build.sh` writes them again from the raw data.
