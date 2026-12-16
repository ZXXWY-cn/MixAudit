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

[Full documentation](https://github.com/ZXXWY-cn/MixAudit) · [Live demo](https://zxxwy-cn.github.io/MixAudit/) · [Software citation](https://doi.org/10.5281/zenodo.25242319)
