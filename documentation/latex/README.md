# Paper and Report

[paper.pdf](paper.pdf) is the research paper, [report.pdf](report.pdf) the complete report.

```bash
./build.sh      # Windows: build.bat. New numbers, tables and charts, then both PDFs
```

This needs [Tectonic](https://tectonic-typesetting.github.io) or `latexmk` with a TeX distribution.

| Edit this | For |
|---|---|
| `paper.tex` | Text of the paper, author names |
| `report.tex` | Order of the chapters, author names |
| `../*.md`, `../phases/*.md` | Text of the report's chapters. They are converted automatically |
| `sections/` | Results text used in both |
| `figures/` | Diagrams in TikZ |
| `generated/` | **Nothing.** Written by the programs, overwritten each time |

Numbers in the text are macros such as `\OurTrials`, which come from the data. So the text cannot contradict the tables.
