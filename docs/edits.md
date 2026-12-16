# Item edits and grouping sensitivity

Run the paired SWE-bench Verified example from a checkout or use the installed CLI.

```sh
python3 mixaudit.py --group-by repo,repo_size --edits --paper -o sensitivity
mixaudit audit --group-by repo,repo_size --edits --paper -o sensitivity
```

With a custom CSV, place a unique task_id first, followed by all categorical columns and then at least two binary model columns. List every categorical column exactly once. The first requested field is primary. Each field defines a separate partition, not a Cartesian product.

```csv
task_id,repo,difficulty,A,B
a,x,easy,1,0
b,y,hard,1,0
c,y,easy,0,1
```

```sh
mixaudit audit input.csv --group-by repo,difficulty --edits -o experiment
```

In the browser, enter `repo,difficulty` in Group fields before dropping the CSV. Clear this field for standard single-grouping CSVs. A paired upload calculates edits automatically. Use the grouping selector to inspect each view. Changing views resets manual weight adjustments. The comparison table always uses initial bounds. Each field needs at least two distinct nonempty levels. The CLI applies common ratio bounds across views. Use label-specific locks only in a single view.

## Minimum edits

For each pair with a strict original leader, let a and b count items solved exclusively by the leader and challenger. Let d = a − b > 0 and n be the total item count. The analysis uses the observed item-weighted order, independently of group weights, ratio bounds and locks.

- Deleting one leader-only win reduces the gap by one. A tie needs d deletions if d < n. A strict reversal needs d + 1 deletions if b > 0. Otherwise the corresponding event is impossible. At least one item must remain.
- A replacement removes an item and adds a new item with an arbitrary binary outcome for this pair, preserving n. It can reduce the gap by at most two. Replacing a leader-only win with a challenger-only win achieves two, and replacing it with a shared outcome achieves one. Thus a tie needs ceil(d/2) replacements and a reversal needs floor(d/2) + 1. These are worst-case lower bounds when new items have unknown outcomes. Feasibility in a real replacement pool is not guaranteed.
- Each pair is analyzed separately. Original ties are excluded. Empty CSV fields and dashes mean impossible. An all-tied input yields headers only.
- With `--edit-ids`, the CSV and HTML include every leader-only task ID. Any subset of the required size witnesses the deletion when feasible. IDs can be sensitive. Counts alone are the default with `--edits`.

## Comparing partitions

`groupings.csv` reports group count, smallest group size, unconstrained equal-weight strict reversals, minimum tie TV among strictly reversible pairs, and the percentage of originally non-tied pairs that can strictly reverse below 5% TV. Unavailable metrics are blank. The primary field drives standard exports and CLI simulations. The HTML includes the alternative views. The base scores and edit counts are invariant because the rows are fixed.

In the bundled demo, repo_size bins repositories by their count in the 500-item snapshot (small 1–9, medium 10–49, large 50+). Equal weighting across bins differs from equal weighting across repositories. Coarsening limits which shifts are available. A lower V(5%) alone does not establish a better partition. The bins describe representation in the snapshot, not repository code size or task difficulty.

`--paper` adds groupings.tex and/or edits.tex. The edits table shows up to ten pairs ordered by minimum deletions to reverse. The full results are in edits.csv.

```python
import mixaudit
r = mixaudit.audit("input.csv", group_by=["repo", "difficulty"], edits=True)
print(r["groupings"], r["edits"])
```
