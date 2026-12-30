"""Prepares the project on a new computer: Python environment, packages, dashboard.

Started by ``setup.sh`` (macOS, Linux) or ``setup.bat`` (Windows). Safe to run again. Everything is
installed inside the project folder, in ``.venv`` and ``frontend/node_modules``.
"""

import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = sys.platform == "win32"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def stop(message: str) -> None:
    raise SystemExit(f"\n{message}\nHelp: documentation/00-getting-started.md")


def run(*command: str, folder: Path = ROOT) -> None:
    if subprocess.run(command, cwd=folder).returncode:
        stop(f"This step failed: {' '.join(command)}")


def node_is_new_enough() -> bool:
    node = shutil.which("node")
    if node is None or shutil.which("npm") is None:
        return False
    answer = subprocess.run([node, "--version"], capture_output=True, text=True).stdout
    try:
        major, minor = (int(x) for x in answer.strip().lstrip("v").split(".")[:2])
    except ValueError:
        return False
    return (major, minor) >= (22, 12) or major == 20 and minor >= 19


def main() -> None:
    if sys.version_info < (3, 12):  # noqa: UP036, this file runs before any package is installed
        stop("Python 3.12 or newer is needed.")
    print(f"1/3 Python environment ({sys.version.split()[0]})", flush=True)
    if not PYTHON.exists():
        try:
            venv.create(ROOT / ".venv", with_pip=True)
        except subprocess.CalledProcessError:
            stop("The environment could not be created. On Ubuntu: sudo apt install python3-venv")
    print("2/3 Python packages", flush=True)
    run(str(PYTHON), "-m", "pip", "install", "--quiet", "--editable", ".[dashboard,dev]")
    print("3/3 Dashboard", flush=True)
    npm = shutil.which("npm")  # npm.cmd on Windows
    if npm is not None and node_is_new_enough():
        run(npm, "ci", "--no-fund", "--no-audit", folder=ROOT / "frontend")
        run(npm, "run", "build", folder=ROOT / "frontend")
    else:
        print("    Skipped: Node.js 20.19+ or 22.12+ was not found. Everything except the web page "
              "works without it.")
    start = "start.bat" if WINDOWS else "./start.sh"
    print(f"\nReady. Start the dashboard with: {start}")


if __name__ == "__main__":
    main()
