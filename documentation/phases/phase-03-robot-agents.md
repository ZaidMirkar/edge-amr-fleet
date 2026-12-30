# Phase 3: Robot Agents

## 1. What this phase delivers

Each robot now estimates its own position, notices objects that are not on the floor plan, drives a route and limits
its speed so it can always stop. Routes are still given from outside, and robots do not talk to each other yet.

## 2. One control tick inside a robot

<!-- figure: step | One control step of a robot -->
```mermaid
flowchart LR
  F[SensorFrame] --> P[Predict pose from odometry]
  P --> M[Correct with marker, if any]
  M --> S[Correct with lidar against floor plan]
  S --> O[Find foreign objects]
  O --> T[Path tracker proposes v, w]
  T --> H[Safety shield caps v]
  H --> C[ActuatorCommand]
```

## 3. File by file

| File | Purpose and details |
|---|---|
| `backend/hal/driver.py` | `RobotDriver`: the three methods (`read`, `write`, `emergency_stop`) any robot body must provide |
| `backend/hal/hardware_template.py` | Skeleton for a physical robot. Every method raises `NotImplementedError`, so it cannot be mistaken for working code |
| `backend/hal/__init__.py`, `backend/agents/__init__.py`, `backend/collision_avoidance/__init__.py` | Package descriptions only |
| `backend/core/types.py` (changed) | Added `ActuatorCommand` (velocity plus pick, drop or charge) and the load barcode and charging flag in `SensorFrame` |
| `backend/core/config.py`, `configs/default.yaml` (changed) | New `agent` section: cruise speed, reaction time, shield margins, obstacle confirmation time |
| `backend/core/geometry.py` (changed) | `raycast_faces` also reports which way the hit wall faces, needed for map matching |
| `backend/agents/localization.py` | Extended Kalman filter: odometry prediction, marker update with outlier gate, lidar map matching |
| `backend/agents/perception.py` | Separates lidar returns into floor plan and foreign objects, and keeps a map of blocked cells |
| `backend/agents/tracking.py` | Follows a cell path: drives straight runs, stops and turns at corners, never enters a cell beyond its limit |
| `backend/agents/decision_log.py` | Stores the rule and values behind each decision and builds the sentence from them |
| `backend/agents/agent.py` | Connects the modules above |
| `backend/collision_avoidance/shield.py` | Stopping-distance formula, its inverse, and the speed limit |
| `backend/simulation/world.py`, `lockstep.py`, `demo.py` (changed) | `World.apply` carries out actuator commands; the runner accepts them; `full_route` gives cell-by-cell test routes |
| `tests/test_agent.py` | 18 tests, from single formulas to complete routes on three seeds |
| `experiments/__init__.py`, `experiments/parallel.py` | Runs independent trials on several cores, leaving two free |
| `experiments/localization_accuracy.py` | Position error against ground truth over many seeds |
| `check.sh` | Runs every test file, linting and typing in parallel. Fails if any of them did not run |

## 4. How the methods work

**Kalman filter.** Odometry moves the estimate and grows its covariance P. Each measurement z with noise R corrects it:

    K = P Hᵀ (H P Hᵀ + R)⁻¹      state += K (z − predicted)      P = (I − K H) P

A marker measures the whole pose, so H is the identity. A marker reading is rejected if its squared, covariance-scaled
error exceeds 16.27 (the 99.9% chi-squared point for 3 values). After three rejections in a row the robot trusts the
marker and restarts, because its own estimate is probably wrong.

**Lidar map matching.** For a wall facing along x at distance X, a beam at world angle φ should measure
`h = (X − x)/cos φ`. Its row of H is `[−1/cos φ, 0, h·tan φ]`. For a wall facing along y it is
`[0, −1/sin φ, −h/tan φ]`. All beams are fused in one step using the information form:

    P_new⁻¹ = P⁻¹ + Hᵀ H / σ²

Beams differing from the plan by over 25 cm are skipped, since they probably hit a robot or pallet.

**Foreign objects.** A return more than 12 cm from any rack or wall is foreign. A cell becomes *blocked* after a
foreign object has stayed in it for 1 s, and reopens when the lidar sees through it.

**Safety shield.** The allowed speed is the inverse of the stopping distance:

    v_safe(gap) = −a·t_r + √((a·t_r)² + 2·a·gap)

The full gap counts for racks. For foreign objects only half counts, because the object may be a robot that also needs
room to stop. The shield can only lower the speed.

## 5. Problems found and fixed

| Problem | Fix |
|---|---|
| Robots sometimes froze at a narrow entrance: the estimate was up to 12 cm wrong sideways, so the shield correctly refused to continue | Added lidar map matching. RMS error is now 5 mm |
| The first accuracy test overstated the error by up to 7.5 cm | It compared the estimate with the true position one tick later. Both now refer to the same instant |
| The first parallel check script skipped two test files without failing | Rewritten to fail if any file does not run |

## 6. Known limits

- The robot must be told its starting pose. It cannot find itself from nothing.
- The floor plan is exact and racks are perfectly straight.
- `hardware_template.py` is a template only.
- The shield looks along the driving direction. It cannot protect a stopped robot from being hit.

## 7. How to run

```bash
./check.sh
python -m experiments.localization_accuracy      # 40 seeds
```

## 8. Viva questions

**Why is the shield separate from the planner?** Planning depends on messages, maps and complex code. The shield depends
only on the robot's own lidar and one formula, so a planning bug cannot remove it.

**Why use only half the gap?** Two robots driving at each other each need their full stopping distance. If both used
the whole gap they would collide in the middle.
