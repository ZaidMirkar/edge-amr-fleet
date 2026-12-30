# Documentation

| Document | Content |
|---|---|
| [00-getting-started.md](00-getting-started.md) | Installation, first hour, learning path, exercises, glossary |
| [latex/paper.pdf](latex/paper.pdf) | Research paper |
| [latex/report.pdf](latex/report.pdf) | Complete report: the documents below as chapters |
| [01-architecture.md](01-architecture.md) | Design and evaluation plan, written first |
| [02-project-report.md](02-project-report.md) | All topics, with likely viva questions |
| [03-algorithms.md](03-algorithms.md) | Every algorithm step by step, with examples you can run |
| [04-results.md](04-results.md) | All tests and simulations. Generated |
| [video/](video/) | 3-minute explainer video with its script |
| [phases/](phases/) | How each part was built, file by file |
| [evidence-log.md](evidence-log.md) | Every measured result, with its command, and every design decision |
| [results/](results/) | [Tables](results/tables.md), charts and the data behind them |
| [hardware-deployment.md](hardware-deployment.md) | Raspberry Pi, Jetson, network, ROS 2. Not verified on hardware |

The Markdown files are the originals. `latex/build.sh` turns them into the report, refreshes all numbers and builds both PDFs; it
needs `tectonic` or `latexmk`. Files in `latex/generated/` are overwritten each time.
