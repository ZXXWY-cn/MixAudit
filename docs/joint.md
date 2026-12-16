# Joint uncertainty analysis

Compare the two sources of variation in one run. The default example is SWE-bench Verified. Supply a paired binary CSV with one row per observation to use your own data.

```sh
mixaudit audit --joint --simulate 10000 --tv-budget 0.05 --seed 42 --paper -o experiment
```

In a checkout, replace `mixaudit audit` with `python3 mixaudit.py`. In Python, explicitly retain grouped outcome vectors.

```python
import mixaudit

r = mixaudit.audit("paired.csv", retain_pairs=True, bootstrap=0)
s = mixaudit.simulate(r, draws=10000, budget=0.05, seed=42, joint=True)
for arm in (s["sampling"], s, s["joint"]):
    print(arm["any_flip"])
```

### Estimand and procedure

The observed item-weighted order is fixed as the reference in every draw. Originally tied pairs are omitted. For each remaining pair (A, B) with A ahead, a flip requires B to lead by more than 1e-12. The any-pair event is the union of these events in the same draw. If every pair starts tied it is undefined.

For each group of size n, sample n observations with replacement. Each draw selects the entire vector of model outcomes for an observation. Group sizes stay fixed. Independently generate a weight vector from the [bounded radial law](simulation.md) using the original group weights, TV budget, active ratios and locks. In each iteration compute the following three score vectors.

| Arm | Within-group rates | Weights |
|---|---|---|
| Sampling | Resampled | Original |
| Reweighting | Observed | Perturbed |
| Joint | Same resample as sampling | Same perturbation as reweighting |

The arms share draws. Do not add the probabilities or interpret differences as independent. Joint reversal frequency can be lower than either separate frequency. At zero TV, joint and sampling agree exactly. A weight lock leaves within-group resampling active. Singleton groups always reproduce the observed outcome. Small groups may underestimate uncertainty. Correlated or clustered questions need a suitable resampling design before making population claims.

The estimates describe sensitivity under an empirical model. They are neither predictions of a real-world ranking change nor significance tests. The 95% Wilson intervals quantify Monte Carlo error per event, without simultaneous coverage. Any-pair rates depend on how many models are compared. Inspect individual pairs before interpreting high values.

### Reproduction and output

- The CLI defaults to 1,000 draws for `--joint`. The demo uses 10,000. The separate pooled paired bootstrap for baseline score intervals is controlled by `--bootstrap`. Setting it to zero leaves joint analysis enabled.
- Mulberry32 uses seed S for perturbations and unsigned S XOR 0x9E3779B9 for resampling. Group names use UTF-16 order. Within each group, binary outcome vectors are sorted lexicographically in baseline model order. Keep the original column order to reproduce tied model ordering.
- In `simulation.json`, the existing top-level `any_flip` and `pairs` retain their reweighting-only meaning. The `sampling` and `joint` objects contain the same statistics. Each event has count, probability and ci95. The CLI applies joint analysis to the primary input only.
- With `--paper`, use `paper/joint.tex` for the any-pair comparison. The manifest records settings and singleton group names. The HTML allows reruns using sorted group-level outcome vectors. These vectors omit item IDs but may still reveal individual results, especially for tiny groups. Review the HTML before sharing. Standard exports without `--joint` omit these vectors.
- Grouped counts and normalized score units cannot recover paired dependence. Drop a per-item CSV into the browser for interactive joint analysis. Changing inputs cancels stale runs.

For the bundled 500 items, 11 models and 53 initially non-tied pairs with seed 42, TV cap 5%, no extra constraints and 10,000 draws, the any-pair counts are 9,424 (sampling), 665 (reweighting) and 9,596 (joint).
