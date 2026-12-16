# Paper Mode

From a checkout run `python3 -m pip install .` to install the command, or replace `mixaudit audit` below with `python3 mixaudit.py` for a zero-install run. The wheel contains the offline template and grouped and paired SWE-bench Verified demos. The full source distribution includes the remaining example data, import scripts and tests.

```sh
mixaudit audit --paper --lang en -o demo
mixaudit audit examples/swebench_instances.csv --simulate 10000 --tv-budget 0.05 --seed 42 --paper -o experiment
```

Use a separate output directory for each experiment. The paper files describe the primary CSV at generation time. Browser edits, additional presets and manual slider positions do not change them. Rerunning with `--paper` replaces generated files. A normal run leaves any earlier paper directory untouched.

| File under paper/ | Interpretation |
| --- | --- |
| edits.tex and groupings.tex | Optional [edit and partition tables](edits.md) |
| divergences.tex | Optional [minimum divergence table](experiments.md) |
| joint.tex | Optional any-pair comparison for [joint analysis](joint.md) |
| results.tex | Original and equal-weight scores, outer rank bounds and optional paired bootstrap intervals for original scores |
| stability_table.tex | Reversible pairs at 1%, 5%, 10% and 20% TV. An all-tied baseline produces N/A. |
| sensitivity.svg | Step curve over TV budgets up to 20%. The value at an exact threshold is the lower value. |
| influence.svg | Strict pair reversals after omitting each group and renormalizing remaining weights |
| methodology.md | English methods draft tailored to the actual run |
| reproducibility.json | SHA-256 of the primary input and the other generated paper files, version, group sizes, constraints, enabled resampling and simulation settings |
| citation.bib | Software citation using the concept DOI. Cite the benchmark and underlying model results separately. |

The stability table and rank bounds use active constraints. Equal-weight and omission scenarios are unconstrained references. The plot measures the share of pairs with an attainable reversal. Monte Carlo estimates the frequency of reversals under a specified sampling law. See [simulation notes](simulation.md). Keep the input CSV and, when enabled, simulation.json and bootstrap.csv alongside the paper files.

## LaTeX

Use the table fragments from the report directory. For non-Latin labels use XeLaTeX or LuaLaTeX with a font covering the relevant script. Review long labels and multi-page results before submission.

```tex
\documentclass{article}
\usepackage{booktabs,graphicx}
\begin{document}
\begin{table}
  \centering
  \resizebox{\linewidth}{!}{\input{paper/results.tex}}
  \caption{Original scores and sensitivity to group weighting.}
\end{table}
\begin{table}
  \centering
  \input{paper/stability_table.tex}
  \caption{Share of non-tied pairs with an attainable strict reversal.}
\end{table}
\end{document}
```

## Python

```python
import mixaudit

result = mixaudit.audit("results.csv", min_ratio=0.5, max_ratio=2)
simulation = mixaudit.simulate(result, draws=10000, budget=0.05, seed=42)
print(simulation["any_flip"])
```

## Building distributions

Use a fresh environment. The commands below only build and validate local packages.

```sh
python3 -m pip install build twine
python3 -m build
python3 -m twine check --strict dist/*
```

With --robustness-ci and --allocate, Paper Mode also writes robustness_ci.tex and allocation.tex. TV and V are fractions. See [assumptions](design.md).
