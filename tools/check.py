"""Runs every check side by side: one process per test file, plus style and types.

Started by ``check.sh`` or ``check.bat``. Extra arguments go to pytest. The result of each test is
kept in ``output/tests`` for ``experiments/results.py``. The exit code is 0 only if all passed.
"""

import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "output" / "tests"
SYSTEMS = ("win32", "darwin", "linux")


def last_duration(name: str) -> float:
    """Seconds this test file took last time. Unknown files count as slow."""
    try:
        return float(ET.parse(REPORTS / f"{name}.xml").getroot()[0].get("time", "inf"))
    except (OSError, ET.ParseError, IndexError):
        return float("inf")


NOTHING_SELECTED = 5  # pytest's exit code if a file has no test that matches the arguments


def run(job: tuple[str, list[str]]) -> tuple[str, bool, str]:
    name, command = job
    env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
    done = subprocess.run([sys.executable, "-m", *command], cwd=ROOT, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    good = done.returncode == 0 or bool(sys.argv[1:]) and done.returncode == NOTHING_SELECTED
    return name, good, done.stdout.decode("utf-8", "replace").strip()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # the console may not know every character
    files = sorted((ROOT / "tests").glob("test_*.py"), key=lambda f: -last_duration(f.stem))
    shutil.rmtree(REPORTS, ignore_errors=True)
    REPORTS.mkdir(parents=True)
    jobs = [("style", ["ruff", "check", "--no-cache", "."])]
    for file in files:  # the slowest first, so that none of them is left over at the end
        jobs.append((file.stem, ["pytest", "-q", "-p", "no:cacheprovider",
                                 f"--junitxml={REPORTS / file.stem}.xml", str(file),
                                 *sys.argv[1:]]))
    jobs += [(f"types {s}", ["mypy", "backend", "tools", "experiments", "--platform", s,
                             "--cache-dir", f".mypy_cache/{s}"]) for s in SYSTEMS]
    good = True
    with ThreadPoolExecutor(min(6, max(2, os.cpu_count() or 2))) as pool:
        for name, passed, text in pool.map(run, jobs):
            lines = text.splitlines() or ["no output"]
            print(f"ok     {name}: {lines[-1]}" if passed
                  else "\n".join([f"FAILED {name}", *lines[-45:]]), flush=True)
            good &= passed
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
