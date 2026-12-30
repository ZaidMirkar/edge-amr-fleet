# Tools

What the scripts in the main folder do. It is written once in Python, so that `.sh` (macOS, Linux) and `.bat` (Windows) cannot drift apart.

| File | Started by | Purpose |
|---|---|---|
| `install.py` | `setup.sh`, `setup.bat` | Creates `.venv`, installs the packages and builds the dashboard. Uses only what Python brings along |
| `check.py` | `check.sh`, `check.bat` | Runs style, types and each test file as separate processes, the slowest first. Types are checked for all three systems |

`start.sh` and `start.bat` call `backend.main dashboard`, and `documentation/latex/build.*` call `build.py` next to them.

## Think about it

1. Why does `install.py` not import anything from `backend`?
2. `check.py` checks the types three times. Which mistakes does that find on a computer that only has one of the systems?
