"""Runs the examples in the guides, so that no student is shown a wrong answer."""

import doctest
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIPPED = {".venv", "node_modules", "output"}
GUIDES = sorted(p for p in ROOT.rglob("*.md")
                if not SKIPPED & set(p.relative_to(ROOT).parts) and ">>> " in p.read_text("utf-8"))


def test_there_are_examples() -> None:
    assert ROOT / "documentation" / "03-algorithms.md" in GUIDES


@pytest.mark.parametrize("path", GUIDES, ids=lambda p: str(p.relative_to(ROOT)))
def test_examples_give_the_printed_answers(path: Path) -> None:
    text = "\n".join("" if line.startswith("```") else line
                     for line in path.read_text("utf-8").splitlines())
    test = doctest.DocTestParser().get_doctest(text, {}, path.name, str(path), 0)
    log: list[str] = []
    result = doctest.DocTestRunner(verbose=False).run(test, out=log.append)
    assert result.attempted > 0
    assert result.failed == 0, "".join(log)
