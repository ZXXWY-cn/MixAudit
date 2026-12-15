# MixAudit

**How much would the test mix have to change to reverse a ranking?**

A small offline tool for grouped accuracy and pass rates. Give it solved counts per group. Get a standalone bilingual HTML report (`zh` / `en`) with interactive weight controls, sensitivity curves, and three CSV files. Python 3.9+, standard library only.

**Live Demo (no Python install required — drag & drop your CSV in-browser):** https://zxxwy-cn.github.io/MixAudit/

## Quick start · 快速开始

From the project directory, run the included example and open `mix-report/index.html` in your browser.

```sh
python3 mixaudit.py
python3 -m unittest -v
```

分析自己的数据，指定独立的输出目录。重复运行会覆盖该目录下的同名报告。

```sh
python3 mixaudit.py my_results.csv -o my-report
python3 mixaudit.py my_results.csv -o my-report --lang en --open
python3 mixaudit.py my_results.csv -o my-constrained --min-ratio 0.5 --max-ratio 2.0 --lock tiny_group
python3 mixaudit.py examples/swebench_instances.csv -o my-boot --bootstrap 1000 --seed 42
```

In Python, call `from mixaudit import audit, export, stability_curve` and then `res = audit("my_results.csv", min_ratio=0.5, max_ratio=2.0, locked=("tiny_group",)); export(res, "my-report")` (or pass `lang="en"`), and `stability_curve(res)` for exact `Fraction` values of $V(\varepsilon)$.

## Input · 输入

UTF-8 CSV. One row per disjoint group. First column is a unique group name, second must be `tasks`, remaining columns are integer counts of successful tasks for each system.

```csv
group,tasks,Alpha,Beta
code,80,72,64
math,20,10,14
```

上例中 Alpha 得分为 82%，Beta 为 78%。数学题权重达到三分之一时两者打平。各组等权时 Beta 以 75% 反超 Alpha 的 70%。

至少两组、两个模型。每组的题数必须为正整数。每个模型列填答对数，不能填百分比或留空。所有系统必须在相同题目上评测，且每道题只属于一个组。汇总数据本身不能验证这一前提。不要把缺失结果直接当作错误。请使用可信 CSV，特别是将结果导入电子表格时。

**Per-instance 0/1 CSV (enables Paired Bootstrap · 启用配对 Bootstrap)：**

If you have per-question pass/fail outcomes (`0` or `1`), use `task_id,group,model1,model2,...` (or `instance_id` / `repo` / `category` / `subject`). MixAudit automatically aggregates group counts and runs `1000` paired bootstrap resamples (95% CI, `P(Rank #1)`, and pairwise win-rate matrix).

```csv
task_id,group,Alpha,Beta
q1,code,1,1
q2,math,0,1
```

## Results · 输出

- `index.html` — interactive offline dashboard (`中文 / EN` toggle, plus print-friendly B&W mode). 支持网页端直接拖拽/导入分组或逐题 0/1 CSV 实时计算、实时权重变化约束（下限/上限倍率与分组锁定）、可行名次区间（Rank Envelope）、配对 Bootstrap 95% 置信区间与胜率矩阵、自动生成中英文分析摘要与一键复制、单组滑块与多组联合微调、排名反转热力图、排名稳定性曲线 $V(\varepsilon)$、敏感性总览表，以及导出自定义权重 CSV、SVG 矢量图与 LaTeX (`booktabs`) 论文表格。
- `scores.csv` — original, equal-group and leave-one-group-out scores in percent. A reversal requires opposite strict orderings. Ties in either ordering do not count.
- `thresholds.csv` — interior ties when one group varies and other weights stay proportional. For local score gap x and pooled remaining gap y, the tie is at y/(y−x) when signs differ.
- `margins.csv` — minimum share of total weight to move to reach a tie anywhere on the probability simplex. Each move lists source, destination and percent of total mass. A blank cost means one model leads in every group. A tie on the boundary need not allow a reversal.
- `bootstrap.csv` — emitted for per-instance `0/1` inputs: per-model accuracy, 95% paired bootstrap CI, standard error (pp), and `P(Rank #1)`.

## What the margin measures · 最小转移量

Fix observed group rates. Write d for the vector of differences between the leading and trailing model and p for the initial group weights. Minimize ½∑|qᵢ−pᵢ| over nonnegative weights q summing to 1 with q·d = 0. Each unit moved from group i to j reduces the lead by dᵢ−dⱼ. Moving to a minimum-gap group maximizes this reduction for each donor. Taking from the largest gaps first therefore achieves the minimum mass. The last move may be fractional. The script compares exact fractions before rounding for display.

允许任意组间重新分配权重，求打平所需的最小总变差距离。该数值与单组临界权重不同。它不是要删掉的题数，也不是排名翻转概率。极少量样本可能主导最坏情景。报告以观测值不变为前提，不推断总体显著性，不估计新题表现。网页滑块步长为 0.01 个百分点，精确交点见 CSV（保留六位小数）。

## Rank stability curve · 排名稳定性曲线

For a total variation budget $\varepsilon$, count the originally non-tied pairs whose order can reverse.

```math
V(\varepsilon)=\frac{\#\{(i,j)\in R : d_{ij} \lt \varepsilon\}}{\# P}
```

Here $P$ contains all originally non-tied pairs, $R$ is its reversible subset and $d_{ij}$ is the minimum total variation needed for a tie. Equality alone does not reverse the order. If $P$ is empty the rate is undefined. Different pairs counted in $V(\varepsilon)$ may correspond to different weight redistributions and need not all reverse simultaneously under a single reweighting. In the SWE-bench example (53 non-tied pairs out of 55), `stability_curve()` reports exact fractions and the dashboard renders the step curve interactively.

## Worked example · 示例

[Source submissions](examples/SOURCES.md) · [SWE-bench grouped counts](examples/swebench.csv) · [SWE-bench per-instance 0/1](examples/swebench_instances.csv) · [MMLU-Pro 14-discipline counts](examples/mmlu_pro.csv)

The 11 selected mini-SWE-agent submissions share 500 SWE-bench Verified tasks across 12 repositories. Giving every repository equal weight reverses six pairs. Excluding Django reverses four. This is a sensitivity study of selected runs, not a new official leaderboard.

在示例中选择 Django、Claude Opus 4.6 和 Gemini 3 Flash。Django 占比从 46.2% 降到 40% 时，二者顺序改变。单组临界点约 41.71%。注意 Flask 仅有一题，仓库等权会显著放大它的影响。

MIT for code. The source data remain subject to their original terms.
