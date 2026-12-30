"""Converts the Markdown documents into chapters of the LaTeX report.

    python -m experiments.latex_docs      # writes documentation/latex/generated/doc-*.tex

The Markdown files stay the only source of the text. Supported is what they use: headings, tables,
lists, quotes, code, links and bold text. Two comments steer the result:

    <!-- figure: NAME | CAPTION -->       before a Mermaid block: use figures/NAME.tex instead
    <!-- latex: NAME --> ... <!-- /latex --> use NAME.tex instead of the enclosed text
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS, OUT = Path("documentation"), Path("documentation/latex/generated")
CHAPTERS = {"report": "02-project-report.md", "architecture": "01-architecture.md",
            "algorithms": "03-algorithms.md", "results": "04-results.md",
            "deployment": "hardware-deployment.md", "evidence": "evidence-log.md"}
SYMBOLS = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#",
    "%": r"\%", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
    "<": r"\textless{}", ">": r"\textgreater{}", "|": r"\textbar{}", '"': r"\textquotedbl{}",
    "├": "|", "└": "`", "│": "|", "─": "-", "–": "--",
}
MATH = {
    "θ": r"\theta", "φ": r"\varphi", "Φ": r"\Phi", "σ": r"\sigma", "ρ": r"\rho", "η": r"\eta",
    "α": r"\alpha", "β": r"\beta", "ω": r"\omega", "≥": r"\geq", "≤": r"\leq", "≠": r"\neq",
    "√": r"\surd", "−": r"-", "·": r"\cdot", "×": r"\times", "²": r"^2", "¹": r"^1", "⁻": r"^-",
    "ᵀ": r"^\top", "δ": r"\delta", "∞": r"\infty", "→": r"\rightarrow",
}
SYMBOLS |= {k: rf"\ensuremath{{{v}}}" for k, v in MATH.items()}


def escape(text: str) -> str:
    if unknown := {c for c in text if ord(c) > 0xFF and c not in SYMBOLS}:
        raise ValueError(f"no LaTeX equivalent for {sorted(unknown)} in: {text[:80]}")
    return "".join(SYMBOLS.get(c, c) for c in text)


def code(text: str) -> str:
    """Typewriter text that may break after separators, so that long paths fit into tables."""
    separated = re.sub(r"(\\_|[/.,=])", r"\1\\allowbreak{}", escape(text))
    return r"\texttt{" + separated.replace("--", "-{}-") + "}"


def inline(text: str) -> str:
    out = []
    for part in re.split(r"(`[^`]+`|\*\*.+?\*\*|(?<!\w)\*[^*\s][^*]*\*|\[[^\]]+\]\([^)]+\))", text):
        link = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", part)
        if link and link[2].startswith("http"):
            address = re.sub(r"([%#])", r"\\\1", link[2])
            out.append(rf"\href{{{address}}}{{{inline(link[1])}}}")
        elif link:
            out.append(inline(link[1]))
        elif len(part) > 2 and part[0] == part[-1] == "`":
            out.append(code(part[1:-1]))
        elif len(part) > 4 and part.startswith("**") and part.endswith("**"):
            out.append(rf"\textbf{{{inline(part[2:-2])}}}")
        elif len(part) > 2 and part[0] == part[-1] == "*":
            out.append(rf"\emph{{{inline(part[1:-1])}}}")
        else:
            text = re.sub(r"\b([A-Za-z])\\_([A-Za-z])\b", r"\\ensuremath{\1_{\2}}", escape(part))
            out.append(text)
    return "".join(out)


def table(rows: list[str]) -> str:
    if len(rows) < 3 or not re.fullmatch(r"[|\-: ]+", rows[1]):
        raise ValueError(f"not a complete table: {rows[0]}")
    cells = [[c.strip() for c in re.split(r"(?<!\\)\|", r.strip().strip("|"))] for r in rows]
    head, body = cells[0], cells[2:]
    # Width by the square root of the text amount; no column narrower than its longest word.
    amount = [sum(len(r[i]) for r in body if i < len(r)) / max(1, len(body)) + len(h)
              for i, h in enumerate(head)]
    share = [max(a, 6) ** 0.6 for a in amount]
    spec = "".join(
        rf">{{\raggedright\arraybackslash}}p{{\dimexpr {s / sum(share):.3f}\linewidth-2\tabcolsep}}"
        for s in share)
    title = " & ".join(rf"\textbf{{{inline(h)}}}" for h in head)
    lines = [r"{\small\begin{longtable}{@{}" + spec + "@{}}", r"\toprule",
             title + r" \\ \midrule \endhead", r"\bottomrule \endfoot"]
    lines += [" & ".join(inline(c) for c in r) + r" \\" for r in body]
    return "\n".join([*lines, r"\end{longtable}}"])


def block(lines: list[str]) -> str:
    text = "\n".join(escape(line) for line in lines)
    return "\\begin{Verbatim}[commandchars=\\\\\\{\\}]\n" + text + "\n\\end{Verbatim}"


def convert(source: str, own_sections: bool = False) -> str:
    """``own_sections``: "section 7.4" means this document, which is a numbered chapter here."""
    if own_sections:
        source = re.sub(r"(?<!document, )\b([Ss]ection) (\d)", r"\1 @@CHAPTER@@.\2", source)
    source = re.sub(r"<!-- latex: (\S+) -->.*?<!-- /latex -->", r"@@INPUT \1@@", source, flags=re.S)
    lines, out, i, figure = source.splitlines(), [], 0, ("", "")
    while i < len(lines):
        line = lines[i]
        i += 1

        def take(match: str) -> list[str]:
            """The following lines that also match."""
            nonlocal i
            begin = i
            while i < len(lines) and re.match(match, lines[i]):
                i += 1
            return lines[begin:i]

        if m := re.fullmatch(r"@@INPUT (\S+)@@", line):
            out.append(rf"\input{{{m[1]}}}")
        elif m := re.fullmatch(r"<!-- figure: (\S+) \| (.+) -->", line):
            figure = m[1], m[2]
        elif line.startswith("<!--"):
            continue
        elif m := re.match(r"(#+) (?:\d+(?:\.\d+)*\.? )?(.+)", line):
            level = ("chapter", "section", "subsection", "subsubsection")[len(m[1]) - 1]
            lines_needed = {"chapter": 0, "section": 16}.get(level, 10)
            space = rf"\Needspace{{{lines_needed}\baselineskip}}" if lines_needed else ""
            out.append(rf"{space}\{level}{{{inline(m[2])}}}")
        elif fence := re.match(r"( *)```", line):
            body = [x[len(fence[1]):] for x in take(r"(?! *```)")]
            i += 1
            if "math" in line:
                out.append("\\[\n" + "\n".join(body) + "\n\\]")
            elif "mermaid" not in line:
                out.append(block(body))
            elif figure[0]:
                out.append(r"\begin{figure}[htbp]\centering\resizebox{\linewidth}{!}{\input{figures/"
                           + figure[0] + rf"}}}}\caption{{{inline(figure[1])}}}\end{{figure}}")
                figure = ("", "")
            else:
                raise ValueError("a Mermaid diagram needs a figure comment")
        elif line.startswith("|"):
            out.append(table([line, *take(r"\|")]))
        elif line.startswith("    ") and line.strip():
            out.append(block([x[4:] for x in [line, *take(r"    ")]]))
        elif line.startswith(">"):
            text = " ".join(x.lstrip("> ") for x in [line, *take(">")])
            out.append(rf"\begin{{quote}}{inline(text)}\end{{quote}}")
        elif m := re.match(r"(-|\d+\.) ", line):
            kind = "itemize" if m[1] == "-" else "enumerate"
            items: list[str] = []
            for x in [line, *take(r"(-|\d+\.) |  +[^\s`]")]:
                if re.match(r"(-|\d+\.) ", x):
                    items.append(x.split(" ", 1)[1])
                else:
                    items[-1] += " " + x.strip()
            out.append("\n".join([rf"\begin{{{kind}}}", *(rf"\item {inline(x)}" for x in items),
                                  rf"\end{{{kind}}}"]))
        elif line.strip():
            if line.startswith("**") and line.endswith("**"):
                out.append(r"\Needspace{8\baselineskip}")
            rest = take(r"(?![|>#`]|- |\d+\. |<!--|@@|    )\S")
            out.append(inline(" ".join([line, *rest])))
    return ("\n\n".join(out) + "\n").replace("@@CHAPTER@@", r"\thechapter{}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    names = dict(CHAPTERS)
    for path in sorted((DOCS / "phases").glob("phase-*.md")):
        names[path.name[:8]] = f"phases/{path.name}"
    for name, source in names.items():
        (OUT / f"doc-{name}.tex").write_text(convert(
            (DOCS / source).read_text("utf-8"), own_sections=name in ("report", "algorithms")),
            encoding="utf-8")
    phases = "".join(rf"\input{{generated/doc-{n}}}" + "\n" for n in names if n.startswith("phase"))
    (OUT / "doc-phases.tex").write_text(phases, encoding="utf-8")
    print(f"{len(names)} documents converted")


if __name__ == "__main__":
    main()
