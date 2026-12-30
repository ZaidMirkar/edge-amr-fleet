# Project Status

Last updated: 2026-12-30

**All 12 phases are complete.** All 624 trials of the evaluation are done, and paper and report contain the final data. Open: author names,
licence, and everything that needs real hardware.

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
| 11 Experiments | Complete: 624 trials, plus 20 repeats after a fault was corrected (E12.R2) |
| 12 Testing, documentation, deployment | First version. ROS 2, Docker and hardware steps are not verified |
| Research paper | Complete in LaTeX. Final data. Author names are missing |
| GitHub | Uploaded to a private repository. Checks pass on Windows, macOS and Linux. A licence has to be chosen by the owner |

## Next

1. Choose a licence and add it as `LICENSE`.
2. Fill in the author names in `paper.tex` and `report.tex`.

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

## Known limitations (2026-12-30)

- A robot remembers an old waiting circle, so a second deadlock may be reported before it has lasted 1 s. The victim then backs away too early.
- Fixing it changes normal trials, so the evaluated code was not altered.
- Near a broken robot that nobody removes, other robots can block each other for good (E12.R5). Clear the robot, or use `Repair` in the dashboard.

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
