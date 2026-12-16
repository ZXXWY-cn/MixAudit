# MixAudit

[![CI](https://github.com/ZXXWY-cn/MixAudit/actions/workflows/ci.yml/badge.svg)](https://github.com/ZXXWY-cn/MixAudit/actions/workflows/ci.yml)
[![GitHub Pages](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-007969)](https://zxxwy-cn.github.io/MixAudit/)
[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25242319-blue)](https://doi.org/10.5281/zenodo.25242319)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**测试数据分布发生变化时，模型排行榜究竟有多可靠？**

[English](README.md) · 简体中文

MixAudit 是一个零第三方依赖的离线评测排名敏感性分析工具（支持 Python 3.9+ 与纯前端浏览器运行）。只需提供各分组的答对数（或逐题 `0/1` 结果），即可生成双语交互式报告（`中文 / EN`），精确计算最小总变差转移量、受约束可行名次区间、逐题配对 Bootstrap 置信区间，并支持一键导出 SVG 矢量图与 LaTeX（`booktabs`）论文表格。

👉 **[在线演示](https://zxxwy-cn.github.io/MixAudit/)** · 也可以拖入自己的 CSV，在浏览器内离线计算。

## 排名稳健性区间、样本分配与证书

```sh
python3 mixaudit.py audit --robustness-ci 1000 --allocate 1000 --certificate --paper -o design-demo
```

逐题配对数据可估计最小 TV、V(5%) 和最小 KL 的组内 Bootstrap 区间，并按预算分配下一轮题数。仅有汇总分数时可单独生成证书。网页展示生成时的快照。 [Details](docs/design.md)

## 散度分析与批量实验

```sh
python3 mixaudit.py batch --simulate 10000 -o batch-demo
python3 mixaudit.py audit results.csv --divergences --law edge --simulate 10000 --paper -o single
```

第一条命令批量运行 9 个基准的 10 个视图，打开 batch-demo/index.html 查看结果。第二条命令对单个 CSV 分别求 TV、KL 和 Pearson χ² 的最小打平代价。三个量的尺度不同。center、uniform、edge 分别偏向短距离、均匀距离和长距离，均使用同一 TV 上限。[公式与指标解释](docs/experiments.md)

## 最少修改题数与分组敏感性

```sh
python3 mixaudit.py --group-by repo,repo_size --edits --paper -o sensitivity
```

默认示例对同一批 500 道 SWE-bench Verified 题按仓库、仓库入选题量分组。查看 `edits.csv` 和 `groupings.csv`。每对模型独立计算，删除要求保留至少一题，替换允许新题取得任意二元结果，给出理论下界。原始并列排除。使用 `--edit-ids` 会把仅领先者答对的题号写入 CSV 和网页。

自有数据格式为 `task_id,repo,difficulty,A,B`，模型列使用 0/1。用 `--group-by repo,difficulty` 列出模型前所有分组字段，首项为主分组。网页可在导入前填写相同字段，按不同分组切换。[算法与限制](docs/edits.md)

## 联合不确定性分析

在源码目录运行下方命令，或安装后使用 `mixaudit audit` 替代 `python3 mixaudit.py`。默认使用 SWE-bench Verified 的 500 条逐题结果。

```sh
python3 mixaudit.py --joint --simulate 10000 --tv-budget 0.05 --seed 42 --paper -o joint-report
```

报告同时比较仅组内配对抽样、仅调权和两者联合时的严格排名反转概率。结果依赖抽样和扰动假设。单题组无法反映组内波动。仅支持逐题 0/1 数据。启用后 HTML 会保存按组排序的模型答题向量，不含题号，分享前请检查。详见[方法和限制](docs/joint.md)。

## 安装和论文材料导出

在解压后的项目根目录执行以下命令。安装后可在任意目录运行，省略输入文件时使用内置的 SWE-bench Verified 分组示例。

```sh
python3 -m pip install .
mixaudit audit --paper -o demo
mixaudit audit results.csv --paper --simulate 10000 --seed 42 -o experiment
```

也可以免安装运行 `python3 mixaudit.py results.csv --paper -o experiment`。打开 `experiment/paper/` 查看两张 LaTeX 表格、两张 SVG 图、英文方法说明、BibTeX 和 SHA-256 复现记录。仅处理主 CSV，等权和移除分组是无约束参照。每次实验请使用独立输出目录。[论文模板及安装说明](docs/paper.md)

## 蒙特卡洛排名反转概率

```sh
python3 mixaudit.py examples/swebench.csv --simulate 10000 --tv-budget 0.05 --seed 42 -o simulation
```

打开报告即可设置模拟次数、TV 预算和随机种子，查看各模型对及至少一对反转的概率，或下载 JSON。模拟从原始占比出发，遵守倍率上下限和锁定分组。结果取决于扰动分布，95% Wilson 区间只反映模拟误差。Python 端的配对重采样已与网页统一随机数算法，同一种子可能与旧版结果不同。

[计算方法与双端一致性测试](docs/simulation.md) · [复核真实 lm-eval 日志](docs/lm-eval.md#replay-real-logs)

## 导入 lm-evaluation-harness 结果

使用 Python 标准库读取两个或更多模型的评测结果。下面的合成示例无需下载模型，运行后打开 `harness-report/index.html`。

```sh
python3 import_lm_eval.py A=examples/lm_eval/A B=examples/lm_eval/B -o harness.csv --report harness-report --lang zh
```

把 A、B 的路径替换为各自一次运行的 `--log_samples` 输出目录，或都换成 `results_*.json` 文件。默认按任务分组，读取 `acc,none`。可用 `--metric`、`--filter`、重复的 `--task` 选择数据。逐题日志还支持 `--group-by subject` 按 `doc.subject` 分组和配对重采样。汇总模式要求各任务有效题数一致且能还原整数答对数，无法计算配对置信区间。[完整示例及限制](docs/lm-eval.md)

## 内置数据

运行 `python3 build_demo.py --lang zh`，打开 `mix-report/index.html`。10 个预设包含 SWE-bench Verified、MMLU-Pro、MMLU、BIG-Bench Hard、HumanEval+（EvalPerf 的 29 题子集）、MGSM、MMMU 验证集、LiveCodeBench（难度和季度两个视图）与 SWE-bench Multilingual。命令行导出的 CSV 对应首个数据集。单独分析可运行 `python3 mixaudit.py examples/mmmu.csv`。

`group,units,...` 表示按整数计分单位保存的汇总分数。MMLU 四个领域等权，LiveCodeBench 和 EvalPerf 使用 pass@1。计分单位不能当作题数，也不能用于逐题重采样。[数据来源、换算方法及完整 HumanEval+ 导入说明](examples/SOURCES.md#humaneval-import)。

<p align="center">
  <img src="docs/dashboard.png" alt="MixAudit 交互看板（支持 SWE-bench 与 MMLU-Pro 切换）" width="49%">
  <img src="docs/bootstrap.png" alt="两两配对 Bootstrap 胜率矩阵与置信区间" width="49%">
</p>

## 跨数据集对比发现

| 基准测试 | 题目数 | 分组 | 模型数 | 各组等权反转 | 最小转移量 | `V(5%)` |
|---|---:|---:|---:|---:|---:|---:|
| [SWE-bench Verified](examples/swebench_instances.csv) | 500 | 12 个代码仓库 | 11 | 6 对 | 0.1778% | 22.6% (12/53) |
| [MMLU-Pro](examples/mmlu_pro.csv) | 12,002 | 14 个学科 | 6 | 0 对 | 9.3936% | 0.0% (0/15) |

在 SWE-bench 上若将权重限制在 `[0.5×, 2×]` 并锁定极小样本组（`pallets__flask` 与 `mwaskom__seaborn`），`V(5%)` 会从 `22.6%`（`12/53`）下降至 `11.3%`（`6/53`），最小可反转转移量从 `0.1778%` 升至 `1.1077%`。

## 快速开始

```sh
python3 mixaudit.py
python3 -m unittest -v
```

分析自己的评测数据（请指定独立输出目录，重复运行会覆盖该目录下的报告）：

```sh
python3 mixaudit.py my_results.csv -o my-report --lang zh --open
python3 mixaudit.py my_results.csv -o my-constrained --min-ratio 0.5 --max-ratio 2.0 --lock tiny_group
python3 mixaudit.py examples/swebench_instances.csv -o my-boot --bootstrap 1000 --seed 42
```

Python 库调用：

```python
from mixaudit import audit, export, stability_curve

res = audit("examples/swebench_instances.csv", min_ratio=0.5, max_ratio=2.0, locked=("pallets__flask",))
print(stability_curve(res))
export(res, "my-report", lang="zh")
```

## 输入格式

1. **分组汇总 CSV**（`group,tasks,model1,model2,...`）：
   - 每行一个互斥分组；`tasks` 必须为正整数；各模型列填整数答对数（`0 <= solved <= tasks`，不能填百分比或留空）；至少 2 个分组、2 个模型。
2. **逐题 `0/1` CSV**（`task_id,group,model1,model2,...`，表头也支持 `instance_id` 及 `repo`/`category`/`subject`）：
   - 自动汇总各组题数并启用**配对 Bootstrap**（95% 置信区间、`P(Rank #1)`、两两分差 95% CI 与胜率矩阵）。

## 输出文件

- `index.html` — 单文件离线交互看板（中英文切换、黑白打印模式、拖拽导入 CSV、内置数据集切换、实时权重约束、灵敏度曲线、反转热力图、排名稳定性曲线 $V(\varepsilon)$、可行名次区间、配对 Bootstrap 图表、SVG 与 LaTeX 导出及规则摘要）。
- `scores.csv` — 原始加权、各组等权及留一分组的得分与严格反转数。
- `thresholds.csv` — 仅改变单一分组权重（其余组保持原比例）时的内部打平临界点。
- `margins.csv` — 当前约束下达到打平所需的精确最小总变差距离（`reversible`、`tie_only`、`infeasible`、`dominant`、`already_tied`）。
- `bootstrap.csv` — 逐题 `0/1` 输入时额外输出：正确率、95% 置信区间、标准误（pp）与 `P(Rank #1)`。 并列第一均计入，合计可能超过 100%。再次运行无重采样的分析时，已识别的旧结果会归档为 `bootstrap.previous*.csv`。

## 数据来源与协议

- [数据来源与原始提交链接](examples/SOURCES.md)
- 代码采用 MIT 协议开源（[LICENSE](LICENSE)）；所引用的公开评测数据遵循其原始协议。
- 引用元数据：[CITATION.cff](CITATION.cff)
