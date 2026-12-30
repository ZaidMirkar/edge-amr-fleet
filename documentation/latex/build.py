"""Refreshes numbers, tables and charts from the trials, then builds paper.pdf and report.pdf.

Started by ``build.sh`` or ``build.bat``. Needs Tectonic, or latexmk with a TeX distribution.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main() -> None:
    os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
    for step in ("analyze", "results", "latex", "latex_docs"):
        quiet = subprocess.DEVNULL if step == "analyze" else None
        subprocess.run([sys.executable, "-m", f"experiments.{step}"], cwd=ROOT, check=True,
                       stdout=quiet)
    if tool := shutil.which("tectonic"):
        command = [tool]
    elif tool := shutil.which("latexmk"):
        command = [tool, "-pdf", "-interaction=nonstopmode"]
    else:
        raise SystemExit("The LaTeX files are ready. The PDFs need tectonic or latexmk.")
    builds = [subprocess.Popen([*command, f"{name}.tex"], cwd=HERE) for name in ("paper", "report")]
    if any([b.wait() for b in builds]):
        raise SystemExit("A PDF could not be built. See the messages above.")


if __name__ == "__main__":
    main()
