# Intervals, allocation and certificates

Run the included paired SWE-bench example offline.

```sh
python3 mixaudit.py audit --robustness-ci 1000 --seed 42 --allocate 1000 --certificate --paper -o design-demo
```

Open design-demo/index.html. The primary grouping has a fixed snapshot with downloads. Changing sliders leaves the snapshot unchanged. Other datasets and alternate groupings require their own run. The CLI writes files under design/ and archives previous managed results as design.previous.N. Adding --joint embeds anonymized paired outcomes in the page.

## Stratified paired bootstrap

Use one row per item (task_id,group,A,B,...), with outcomes 0 or 1. Within each group draw its original number of rows with replacement, keeping every model on each row together. Recompute ranks, original ties, reversible pairs and margins under the original weight constraints on each draw. The model set and group sizes stay fixed.

robustness_ci.csv and .json report the minimum TV and forward KL (nats) needed to tie a strictly reversible pair, plus V(5%), the fraction of initially non-tied pairs individually reversible within 5% TV. Different pairs can require different weights. TV and V are fractions. These minima may come from different pairs across metrics and draws. The resampling solver uses floating point and a 1e-12 tolerance near strict boundaries.

The central 95% percentile intervals condition on defined draws. No reversible pair makes both minima undefined. All pairs tied makes V undefined. Missing point estimates or fewer than two valid draws suppress the interval. Inspect valid and undefined counts. Singleton groups contribute no resampling variation. Dependence between items, near ties and selection of minima can compromise coverage. These are exploratory intervals, separate from random shift probabilities.

## Planning an independent evaluation

Use --allocate B for a new total budget, --min-per-group 2 for a common floor and optionally --costs costs.json with positive integer costs per item, e.g. {"django__django": 3}. Unlisted groups cost one. There are no inventory caps. Do not treat the plan as extra items to append to the pilot.

For each group average the unbiased within-group variances of paired differences over all unordered model pairs, including ties. Pool by residual degrees of freedom and shrink each variance toward the pool with two prior degrees of freedom. Singletons use the pool. All-singleton or zero pooled variance pilots cannot inform a plan.

Minimize sum(w_g^2 v_g / n_g) for fixed pilot proportions w, regularized variances v and integer counts n under the budget. Equal costs use decreasing marginal gains. Unequal costs use dynamic programming with a 50 million work estimate limit. Use coarser units if needed. Compare against proportional allocation with the same floor, rounding and spending residual affordable units. allocation.csv gives counts and allocation.json also gives costs and predicted variance reduction. Score future group means using w, even if the sampling proportions differ. The objective estimates average score-gap variance under independent sampling. It offers no guarantee of fewer rank reversals.

## Certificate

--certificate also works with aggregate counts. Share certificate.html or the SVG card alongside certificate.json. A Markdown summary and badge.svg are included. The exact decision uses rational TV margins strictly below 1/20 for strictly reversible pairs. The certificate fixes observed scores and constraints. Its 5% threshold is independent of the simulation budget. The input SHA-256 identifies bytes and supplies no signature or independent endorsement.
