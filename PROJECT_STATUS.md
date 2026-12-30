# Project Status

Last updated: 2026-12-30

**Current phase:** 11 (experiments): all 450 trials with 3, 5 and 10 robots are done, the trials with disturbances and 20 robots
are running. 12 (documentation) matches the present software; its results are updated when the trials finish.

| Phase | Status |
|---|---|
| 1 Architecture | Complete, approved 2026-12-30 |
| 2 Environment and simulator | Complete |
| 3 Robot agents | Complete. A fault after restarts between cells was fixed late (E11.6) |
| 4 Peer-to-peer communication | Complete |
| 5 Path planning | Complete |
| 6 Collision avoidance, deadlock and B0 baseline | Complete |
| 7 Task allocation | Complete |
| 8 Battery and failure recovery | Complete |
| 9 Dashboard | Complete, with a 3D view. Physics of people, obstacles and drawing corrected (phase 9 document, section 6) |
| 10 Integration | Complete on one computer. Scripts for Windows (`.bat`), macOS and Linux (`.sh`) |
| 11 Experiments | Running. `python -m experiments.evaluate --list` shows how many trials are done |
| 12 Testing, documentation, deployment | First version. ROS 2, Docker and hardware steps are not verified |
| Research paper | Complete in LaTeX. Final for 3 to 10 robots, preliminary for the rest |
| GitHub | Uploaded to a private repository. Checks pass on Windows, macOS and Linux. A licence has to be chosen by the owner |

## Next

1. Let the evaluation and the training of the learned policy finish.
2. Run `documentation/latex/build.sh` and read the paper again: the text around the numbers may need changes.
3. Choose a licence and add it as `LICENSE`.
4. Fill in the author names in `paper.tex` and `report.tex`.

## Rules that must not drift

- Agents never import `simulation` or read ground truth.
- The dashboard and gateway never coordinate robots.
- Baselines, metrics and trial counts are fixed in section 6 of the architecture. Record any change here with a reason.
- Do not claim a result without a CSV that reproduces it.

## Documentation required in every phase

- `documentation/phases/phase-NN-*.md`: how it was built, with technical details of **every file**, however small.
- `documentation/evidence-log.md`: every measured result and design decision, for the research paper.

## Working method (user, 2026-12-30)

Verify each phase, then continue to the next without waiting. `./check.sh` (`check.bat`) must pass first.

## Open items

- Docker or a Linux machine is not available (needed to verify ROS2 in Phase 12).
- Windows and Linux: setup and all tests pass on GitHub (2026-12-30). Nobody has used the dashboard there by hand yet.

## Known limitations found in the code review (2026-12-30)

- `right_of_way.FAR` (14 m) decides which robots must answer a claim. In a hall with racks much deeper than the default, two robots can
  enter the same aisle from both ends. The shield prevents contact, but they block each other. All supplied layouts are small enough.
- A robot remembers an old waiting circle, so a second deadlock may be reported before it has lasted 1 s. The victim then backs away too early.
- Both change normal trials, so they were not altered while the evaluation runs.

## Changes to the plan

- B0 baseline moved from Phase 11 to Phase 5.
- Robot radius 0.40 m to 0.35 m, near-miss threshold 0.3 m to 0.2 m (reasons: D2.1 and D2.2 in the evidence log).
- Evaluation size (recorded while the first trials were running): 30 paired seeds for the nominal case with 3, 5 and 10
  robots, but only 10 for each disturbance and 8 for 20 robots, because simulation runs at about 12 times real time with
  10 robots and 4 times with 20. Disturbances compare P with B0 only. A run is stopped after 1200 simulated seconds and
  then counts as not finished.
- Blocked aisles: the pallets drop at 40 s, or as soon after as nobody is on the spot or too close to brake (E11.9). Changed
  before any of these trials was recorded. The first 450 trials used the code before this change, the rest the code after it;
  `documentation/results/code.sha256` lists both.
- The forced head-on scenario is an automated test (`tests/test_coordination.py`), not part of the statistics.
