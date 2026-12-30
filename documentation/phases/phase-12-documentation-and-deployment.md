# Phase 12: Testing, Documentation and Deployment

## 1. What this phase delivers

The paper and the report as LaTeX and PDF, a deployment guide, a ROS 2 adapter, Docker files, and a
project folder that is ready for GitHub.

## 2. Documents

| Document | Content |
|---|---|
| `documentation/latex/paper.tex` | Research paper in the IEEE conference layout |
| `documentation/latex/report.tex` | Project report, followed by all other documents as chapters |

No result of the main evaluation is typed into these files by hand. `build.sh` reads the trials, calculates the statistics, writes
numbers and tables, converts the Markdown documents and builds both PDFs.

## 3. What is verified and what is not

| Part | State |
|---|---|
| Robot software, simulator, dashboard | Used on one Mac. All tests also pass on Windows, Linux and macOS on GitHub |
| ROS 2 adapter | Its code ran against stand-in modules only. Real ROS 2 was not available |
| Docker files | Never built |
| Checks on GitHub | Pass on all three systems since 2026-12-30. The first run found a test that failed on Windows only |
| Raspberry Pi and Jetson steps | Never run |

## 4. File by file

| File | Purpose and details |
|---|---|
| `documentation/latex/common.tex` | Packages, diagram styles and folders for both documents |
| `documentation/latex/sections/` | Results section and abstract of the report |
| `documentation/latex/figures/` | Diagrams |
| `documentation/latex/generated/` | Written by the build. Do not edit |
| `documentation/latex/build.sh` | Refreshes everything |
| `documentation/hardware-deployment.md` | Devices, network, ROS 2, bring-up in stages |
| `backend/hal/hardware_template.py` | Skeleton for a real robot's driver |
| `ros2_ws/src/edge_amr/edge_amr/agent_node.py` | ROS 2 node around the robot software |
| `ros2_ws/src/edge_amr/edge_amr/convert.py` | ROS messages to sensor frames and back |
| `ros2_ws/src/edge_amr/` (other files) | Launch file, settings, package description |
| `docker/Dockerfile`, `docker/compose.yaml`, `.dockerignore` | Container for one robot, and an example fleet |
| `README.md` and one `README.md` in `backend`, `frontend`, `configs`, `experiments`, `tests`, `documentation`, `docker`, `ros2_ws` | Start, structure, every file, and all warehouse layouts with maps |
| `configs/layouts/*.yaml` | Eight more layouts. Each names only what differs from `default.yaml` (`extends`, read by `backend/core/config.py`) |
| `.gitignore`, `.gitattributes` | Keep packages, caches, raw runs and keys out of the repository; line ends |
| `.github/workflows/check.yml` | Runs setup and all checks on GitHub on Linux, macOS and Windows |
| `setup`, `start`, `check` (`.sh` and `.bat`) | Short starters. The work is done in `tools/`, once for all systems |
| `backend/core/system.py` | The only code that asks which system it runs on |
| `tests/test_ros_convert.py` | Conversions and the node against stand-in modules |

## 5. How to run

```bash
./check.sh
documentation/latex/build.sh      # needs the LaTeX program tectonic, or latexmk
```
