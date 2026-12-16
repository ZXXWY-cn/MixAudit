# Divergences and batch experiments

From a checkout use `python3 mixaudit.py` in place of `mixaudit`. No model inference is needed.

```sh
mixaudit audit results.csv --divergences --law edge --simulate 10000 --tv-budget 0.05 --paper -o single
mixaudit batch --simulate 10000 --seed 42 --tv-budget 0.05 -o batch-demo
mixaudit batch a.csv b.csv --min-ratio 0.5 --max-ratio 2 --laws uniform center edge -o bounded
```

## Minimum distance to a score tie

For original shares p and candidate shares q the columns in divergences.csv are

- tv = sum |q − p| / 2, in fractions.
- kl_nats = sum q log(q/p), with natural logs and zero terms defined by continuity.
- pearson_chi2 = sum (q − p)²/p, a divergence without a sample-size multiplier.

The three objectives are minimized separately over the same normalized weights, group bounds, locks and zero weighted pair gap. Their optimizing weights can differ. Never compare the raw magnitudes across objectives as though they had common units. TV uses rational arithmetic. The other two are numerical. For group gaps g, the interior solutions have ratios q/p proportional to exp(−βg) for KL and affine in g for Pearson. Clip the ratios to the permitted interval. Nested bisections enforce unit mass and zero gap. A boundary-only tie fills groups by increasing gap and divides residual mass proportionally among equal cutoff gaps. The feasibility checks use absolute tolerance 1e-9 for mass and gap.

An original tie has cost zero. Missing entries mean the tie is unreachable. A tie_only pair cannot strictly reverse, even though its tie cost is finite. The batch minima select strictly reversible pairs only. The dashboard recalculates the selected pair as constraints change. The CLI flag exports all primary pairs and optionally a LaTeX table of up to ten reversible pairs sorted by TV.

## Three distributions of distance

Each draw uses the same relative direction construction and constraint-dependent maximum distance as [the original simulator](simulation.md). Draw U uniformly from [0,1) and travel the following fraction of that distance.

| Law | Fraction | Mean fraction |
| --- | --- | --- |
| center | 1 − sqrt(1 − U), Beta(1,2) | 1/3 |
| uniform | U | 1/2 |
| edge | sqrt(U), Beta(2,1) | 2/3 |

These are conditional distributions along a ray. The direction law and TV cap stay fixed. With the same dataset and seed the three variants use common underlying draws. Differences are paired. Uniform preserves the original default. The law also applies to the reweighting and joint arms of --joint. The frequencies depend on the sampling assumptions. Zero observed flips alone cannot certify impossibility.

## Batch output

Choose a new or empty directory. Supply one or more standard grouped or paired CSVs, or omit the filenames for ten views of nine benchmarks. LiveCodeBench has two views of the same items. Each dataset uses its own original weights, model order and eligible pairs. Batch mode compares reweighting only. For paired sampling, edits or multiple grouping columns run an individual audit.

Open index.html and follow each dataset link. The CSV and JSON links per row give all divergence costs and all requested simulation results, including pairwise frequencies and Wilson intervals. Each individual dashboard starts with the first law. The summary.json manifest includes input SHA-256 hashes, seed, draws, bounds, TV budget and software version. The summary.csv p_* fields are fractions of draws with at least one strict reversal. The reversible column counts pairs that can strictly flip within the budget, each allowed a different shift. A baseline with only ties has undefined event frequencies. Interpret results within each snapshot because model counts, tasks and scoring conventions differ.

```python
import mixaudit
r = mixaudit.audit("results.csv")
print(mixaudit.divergences(r))
print(mixaudit.simulate(r, law="center", seed=42)["any_flip"])
```
