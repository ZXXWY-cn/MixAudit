# MixAudit

How much would the test mix need to change to reverse a model ranking?

MixAudit audits grouped scores or paired binary outcomes. It runs offline on Python 3.9+ with no runtime dependencies.

```sh
python -m pip install mixaudit
mixaudit audit --paper --lang en -o demo
```

Open `demo/index.html` to explore the bundled SWE-bench Verified snapshot.
The `demo/paper` folder contains two LaTeX tables, two SVG figures, a methods draft, a BibTeX entry and reproducibility metadata.

For your own data, use a UTF-8 CSV with one row per group and integer counts.

```csv
group,tasks,Model_A,Model_B
math,60,50,42
history,40,24,30
```

```sh
mixaudit audit results.csv --paper --simulate 10000 --tv-budget 0.05 --seed 42 -o report
```

Use `task_id,group,Model_A,Model_B` with one 0/1 outcome per model per task to enable paired bootstrap intervals.

Run `mixaudit audit --joint --paper -o joint-report` for a three-way comparison of paired within-group resampling, reweighting and combined ranking reversals. This uses the bundled per-item snapshot. Joint HTML reports contain grouped outcome vectors without item IDs.

Run `mixaudit audit --edits --group-by repo,repo_size --paper -o sensitivity` for minimum deletion counts, theoretical replacement bounds and a comparison of two partitions of the same items.

Use `mixaudit batch -o batch-demo` to compare ten built-in views across three radial distributions. Use `mixaudit audit results.csv --divergences` for TV, KL and Pearson chi-square tie costs.

[Full documentation](https://github.com/ZXXWY-cn/MixAudit) · [Live demo](https://zxxwy-cn.github.io/MixAudit/) · [Software citation](https://doi.org/10.5281/zenodo.25242319)

## Robustness intervals, sample planning and certificates

```sh
mixaudit audit --robustness-ci 1000 --allocate 1000 --certificate --paper -o design-demo
```

Use paired items to estimate bootstrap intervals for minimum TV, V(5%) and minimum KL and plan a new evaluation. Aggregate scores support the standalone certificate. The report shows a fixed snapshot. [Details](https://github.com/ZXXWY-cn/MixAudit/blob/main/docs/design.md)
