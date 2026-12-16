# MixAudit

[![CI](https://github.com/ZXXWY-cn/MixAudit/actions/workflows/ci.yml/badge.svg)](https://github.com/ZXXWY-cn/MixAudit/actions/workflows/ci.yml)
[![GitHub Pages](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-007969)](https://zxxwy-cn.github.io/MixAudit/)
[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25242319-blue)](https://doi.org/10.5281/zenodo.25242319)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**How robust are benchmark rankings to changes in test distribution?**

English · [简体中文](README.zh-CN.md)

MixAudit is a zero-dependency, offline Python 3.9+ and browser tool that audits how model rankings change when group weights shift. Give it solved counts per group—or per-instance `0/1` outcomes—and get an interactive bilingual report (`EN / 中文`), exact `Fraction`-based minimum total-variation (TV) margins, constrained rank envelopes, paired bootstrap confidence intervals, publication-ready SVGs, and LaTeX (`booktabs`) tables.

👉 **[Open the Live Demo](https://zxxwy-cn.github.io/MixAudit/)** or drop a CSV into the offline report.

## Robustness intervals, sample planning and certificates

```sh
python3 mixaudit.py audit --robustness-ci 1000 --allocate 1000 --certificate --paper -o design-demo
```

Use paired items to estimate bootstrap intervals for minimum TV, V(5%) and minimum KL and plan a new evaluation. Aggregate scores support the standalone certificate. The report shows a fixed snapshot. [Details](docs/design.md)

## Divergences and batch experiments

```sh
python3 mixaudit.py batch --simulate 10000 -o batch-demo
python3 mixaudit.py audit results.csv --divergences --law edge --simulate 10000 --paper -o single
```

The first command compares ten views of nine benchmarks. Open batch-demo/index.html. The second computes separate TV, forward KL and Pearson chi-square tie minima for one dataset. Compare short, uniform and long radial shifts with center, uniform and edge. [Definitions, commands and interpretation](docs/experiments.md).

## Minimum item edits and grouping sensitivity

```sh
python3 mixaudit.py --group-by repo,repo_size --edits --paper -o sensitivity
```

Compare two partitions of the same 500 SWE-bench Verified items. See edits.csv for exact deletion counts and worst-case replacement bounds. Use groupings.csv and the interactive selector to compare partitions. For custom binary data specify all grouping columns between task_id and the model columns. [Examples, formulas and limitations](docs/edits.md).

## Joint uncertainty analysis

Run the bundled paired SWE-bench Verified example from source. After installation replace `python3 mixaudit.py` with `mixaudit audit`.

```sh
python3 mixaudit.py --joint --simulate 10000 --tv-budget 0.05 --seed 42 --paper -o joint-report
```

Compare sampling alone, reweighting alone and both together for each model pair and for any reversal. Requires per-item binary observations. Joint reports include grouped outcome vectors without item IDs. Review before sharing. [Methods, example results and limitations](docs/joint.md).

## Install and export paper materials

Run these commands from a source checkout. Once installed, the CLI works outside the repository and defaults to a grouped SWE-bench Verified example.

```sh
python3 -m pip install .
mixaudit audit --paper -o demo
mixaudit audit results.csv --paper --simulate 10000 --seed 42 -o experiment
```

Alternatively, run `python3 mixaudit.py results.csv --paper -o experiment` without installing. The primary CSV produces two LaTeX tables, two SVG figures, a methods draft, BibTeX and a SHA-256 manifest in `experiment/paper/`. Use a separate destination per experiment. [Paper Mode guide and LaTeX example](docs/paper.md)

## Monte Carlo reversal probabilities

```sh
python3 mixaudit.py examples/swebench.csv --simulate 10000 --tv-budget 0.05 --seed 42 -o simulation
```

Set the draw count, TV budget and seed in the report to see pairwise and any-reversal probabilities. Download JSON or use the CLI. Draws start from original weights and honor bounds and locks. The 95% Wilson intervals describe simulation error under this sampling law. Python paired bootstrap now shares the browser RNG, so estimates may differ from earlier versions.

[Sampling method and parity tests](docs/simulation.md) · [Real harness log verification](docs/lm-eval.md#replay-real-logs)

## Import lm-evaluation-harness results

Compare two or more runs with the Python standard library. Try the synthetic example offline, then open `harness-report/index.html`.

```sh
python3 import_lm_eval.py A=examples/lm_eval/A B=examples/lm_eval/B -o harness.csv --report harness-report
```

Replace the two paths with separate single-run `--log_samples` folders for paired analysis or two `results_*.json` files for grouped counts. Defaults to `acc,none` grouped by task. See [commands, filters and format requirements](docs/lm-eval.md).

## Built-in datasets

Run `python3 build_demo.py` and open `mix-report/index.html`. Ten presets cover SWE-bench Verified, MMLU-Pro, MMLU, BIG-Bench Hard, HumanEval+ (29-task EvalPerf subset), MGSM, MMMU validation, LiveCodeBench (difficulty and quarter), and SWE-bench Multilingual. CLI exports describe the primary dataset. Run `python3 mixaudit.py examples/mmmu.csv` to export another preset.

The `group,units,...` format stores scaled aggregate scores. MMLU weights four domains equally. LiveCodeBench and EvalPerf use pass@1. Score units cannot be interpreted as question counts or used for paired bootstrap. See [sources and scoring](examples/SOURCES.md) and [full HumanEval+ import](examples/SOURCES.md#humaneval-import).

<p align="center">
  <img src="docs/dashboard.png" alt="MixAudit interactive dashboard with SWE-bench and MMLU-Pro presets" width="49%">
  <img src="docs/bootstrap.png" alt="Pairwise bootstrap win-rate matrix and confidence intervals" width="49%">
</p>

## Cross-benchmark findings · 跨榜单对照

| Benchmark | Tasks | Groups | Models | Equal-wt flips | Min TV | `V(5%)` |
|---|---:|---:|---:|---:|---:|---:|
| [SWE-bench Verified](examples/swebench_instances.csv) | 500 | 12 repos | 11 | 6 | 0.1778% | 22.6% (12/53) |
| [MMLU-Pro](examples/mmlu_pro.csv) | 12,002 | 14 disciplines | 6 | 0 | 9.3936% | 0.0% (0/15) |

Constraining SWE-bench weights to `[0.5×, 2×]` while locking small repositories (`pallets__flask`, `mwaskom__seaborn`) lowers `V(5%)` from `22.6%` (`12/53`) to `11.3%` (`6/53`) and raises the minimum reversal margin from `0.1778%` to `1.1077%`.

## Quick start

```sh
python3 mixaudit.py
python3 -m unittest -v
```

Analyze your own data (specify a separate output folder; re-running overwrites reports in that folder):

```sh
python3 mixaudit.py my_results.csv -o my-report --lang en --open
python3 mixaudit.py my_results.csv -o my-constrained --min-ratio 0.5 --max-ratio 2.0 --lock tiny_group
python3 mixaudit.py examples/swebench_instances.csv -o my-boot --bootstrap 1000 --seed 42
```

In Python:

```python
from mixaudit import audit, export, stability_curve

res = audit("examples/swebench_instances.csv", min_ratio=0.5, max_ratio=2.0, locked=("pallets__flask",))
print(stability_curve(res))
export(res, "my-report", lang="en")
```

## Input formats

1. **Grouped counts CSV** (`group,tasks,model1,model2,...`):
   - One row per disjoint group; `tasks` must be positive integers; model columns must be integer solved counts (`0 <= solved <= tasks`, no percentages or missing cells); at least 2 groups and 2 models.
2. **Per-instance `0/1` CSV** (`task_id,group,model1,model2,...`, also accepts `instance_id` and `repo`/`category`/`subject`):
   - Automatically aggregates group counts and enables **paired bootstrap** (95% CI, `P(Rank #1)`, pairwise diff 95% CIs, and pairwise win-rate matrix).

## Outputs

- `index.html` — self-contained offline dashboard (`EN / 中文`, Print B&W mode, drag-and-drop CSV import, built-in dataset preset switcher, live weight constraints, sensitivity curve, reversal heatmap, rank stability curve $V(\varepsilon)$, feasible rank envelopes, paired bootstrap charts, SVG & LaTeX `booktabs` export, and deterministic summary).
- `scores.csv` — original, equal-group, and leave-one-group-out scores (%).
- `thresholds.csv` — single-group interior tie points when varying one group while keeping remaining weights proportional.
- `margins.csv` — exact minimum total variation (TV) distance to reach a tie under active bounds (`reversible`, `tie_only`, `infeasible`, `dominant`, `already_tied`).
- `bootstrap.csv` — emitted for per-instance `0/1` inputs: accuracy, 95% CI, SE (pp), and `P(Rank #1)`. Ties count for every co-leader, so probabilities may sum to more than 100%. A run without bootstrap archives recognized prior exports as `bootstrap.previous*.csv`.

## Methodology

- **Constrained Minimum Total Variation (`margin`)**: Fixes observed per-group accuracies and minimizes $\frac{1}{2}\sum_g |q_g - p_g|$ over feasible distributions $q$ ($\sum_g q_g = 1$, $l_g \le q_g \le u_g$, $q \cdot d \le 0$) via exact `Fraction` two-pointer greedy transfers from largest to smallest group gaps.
- **Rank Stability Curve $V(\varepsilon)$**: defined as the share of originally non-tied pairs reversible below budget $\varepsilon$:

```math
V(\varepsilon) = \frac{\#\{(i,j)\in R : d_{ij} \lt \varepsilon\}}{\# P}
```

  where $P$ is originally non-tied pairs and $R$ is the reversible subset. Pairs counted in $V(\varepsilon)$ may correspond to different weight redistributions and need not reverse simultaneously.
- **Feasible Rank Envelopes**: Exact pairwise dominance outer bounds `[best_rank, worst_rank]` across all weight vectors permitted by active constraints.

## Sources & License

- [Data provenance & submission links](examples/SOURCES.md)
- MIT License for code ([LICENSE](LICENSE)); underlying benchmark data remain subject to their original terms.
- Citation metadata: [CITATION.cff](CITATION.cff)
