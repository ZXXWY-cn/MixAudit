"""Audit accuracy rankings under changes in group composition. Python 3.9+."""
import argparse
import csv
import json
import io
import math
import sys
import mixaudit_paper
from mixaudit_design import allocate, robustness_ci, certificate, certificate_files, managed_design, write_design
from mixaudit_experiments import LAWS, divergences, batch
from bisect import bisect_right
import webbrowser
from collections import Counter
from fractions import Fraction as F
from itertools import accumulate, combinations
from pathlib import Path

__version__ = "0.12.0"
DATA = Path(__file__).resolve().parent
if (DATA / "mixaudit_data").is_dir():
    DATA = DATA / "mixaudit_data"

INSTANCE_ID_COLS = ("task_id", "instance_id")
INSTANCE_GROUP_COLS = ("group", "repo", "category", "subject")


def read_counts(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = [s.strip() for s in next(reader, [])]
        if len(header) < 4 or header[1] not in ("tasks", "units"):
            raise ValueError("Expected group,tasks,model1,model2,...")
        if not all(header) or len(set(header)) != len(header):
            raise ValueError("Column names must be unique and nonempty")
        models = header[2:]
        sizes, counts = {}, {}
        for i, row in enumerate(reader, 2):
            if not row or not any(c.strip() for c in row):
                continue
            group = row[0].strip()
            if not group or group in sizes or len(row) != len(header):
                raise ValueError(f"Row {i}: missing/duplicate group or wrong width")
            try:
                n, *scores = map(int, row[1:])
            except ValueError as e:
                raise ValueError(f"Row {i}: expected integer counts, no missing values") from e
            if n <= 0 or any(x < 0 or x > n for x in scores):
                raise ValueError(f"Row {i}: require tasks > 0 and 0 <= solved <= tasks")
            sizes[group] = n
            counts[group] = dict(zip(models, scores))
    if len(sizes) < 2:
        raise ValueError("At least two groups required")
    return models, sizes, counts


def read_instances(path, fields=(), selected=None, snapshot=None):
    """Read per-instance 0/1 outcomes: task_id,group,model1,model2,..."""
    source = (io.StringIO(snapshot, newline="") if snapshot is not None
              else open(path, encoding="utf-8-sig", newline=""))
    with source as f:
        reader = csv.reader(f)
        header = [s.strip() for s in next(reader, [])]
        start = 1 + (len(fields) or 1)
        if fields and set(header[1:start]) != set(fields):
            raise ValueError("List every grouping column between task_id and the model scores in --group-by")
        column = header.index(selected) if fields else 1
        if len(header) < start+2 or header[0] not in INSTANCE_ID_COLS or (not fields and header[1] not in INSTANCE_GROUP_COLS):
            raise ValueError("Expected task_id,group,model1,model2,...")
        if not all(header) or len(set(header)) != len(header):
            raise ValueError("Column names must be unique and nonempty")
        models = header[start:]
        sizes, counts, seen_ids, instances = {}, {}, set(), []
        for i, row in enumerate(reader, 2):
            if not row or not any(c.strip() for c in row):
                continue
            if len(row) != len(header):
                raise ValueError(f"Row {i}: wrong column width")
            tid, group = row[0].strip(), row[column].strip()
            if not tid or tid in seen_ids or not group:
                raise ValueError(f"Row {i}: missing/duplicate task_id or missing group")
            seen_ids.add(tid)
            try:
                vals = [int(c) for c in row[start:]]
            except ValueError as e:
                raise ValueError(f"Row {i}: expected 0/1 integer outcomes") from e
            if any(v not in (0, 1) for v in vals):
                raise ValueError(f"Row {i}: outcomes must be 0 or 1")
            sizes[group] = sizes.get(group, 0) + 1
            if group not in counts:
                counts[group] = {m: 0 for m in models}
            for m, v in zip(models, vals):
                counts[group][m] += v
            instances.append((tid, group, dict(zip(models, vals))))
    if len(sizes) < 2:
        raise ValueError("At least two groups required")
    return models, sizes, counts, instances


def _csv_kind(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        header = [s.strip() for s in next(csv.reader(f), [])]
    if len(header) >= 4 and header[0] in INSTANCE_ID_COLS and header[1] in INSTANCE_GROUP_COLS:
        return "instances"
    return "units" if header[1:2] == ["units"] else "tasks"


def _solve_transfers(gaps, weights, bounds=None, stop_at_zero=True):
    """Run exact two-pointer greedy transfers under per-group weight bounds."""
    resolved = {g: (F(0), F(1)) for g in weights} if bounds is None else bounds
    supply, cap = {}, {}
    for g, w in weights.items():
        lo, hi = resolved[g]
        if not (0 <= lo <= w <= hi <= 1):
            raise ValueError(f"Group {g}: require 0 <= lo <= weight <= hi <= 1")
        supply[g] = w - lo
        cap[g] = hi - w
    donors = sorted((g for g in weights if supply[g] > 0), key=gaps.get, reverse=True)
    receivers = sorted((g for g in weights if cap[g] > 0), key=gaps.get)
    remaining = sum(weights[g] * d for g, d in gaps.items())
    moves = []
    di = ri = 0
    while di < len(donors) and ri < len(receivers):
        if stop_at_zero and remaining <= 0:
            break
        src, dst = donors[di], receivers[ri]
        gain = gaps[src] - gaps[dst]
        if gain <= 0:
            break
        avail = min(supply[src], cap[dst])
        amount = min(avail, remaining / gain) if stop_at_zero else avail
        if amount > 0:
            moves.append((src, dst, amount))
            supply[src] -= amount
            cap[dst] -= amount
            remaining -= gain * amount
        if supply[src] == 0:
            di += 1
        if cap[dst] == 0:
            ri += 1
    return moves, remaining


def margin(gaps, weights, bounds=None):
    """Minimum total variation needed to tie under optional weight bounds."""
    moves, remaining = _solve_transfers(gaps, weights, bounds=bounds, stop_at_zero=True)
    if remaining > 0:
        return None, []
    return sum(x[2] for x in moves), moves


def min_achievable_gap(gaps, weights, bounds=None):
    """Minimum weighted score gap achievable under optional weight bounds."""
    _, remaining = _solve_transfers(gaps, weights, bounds=bounds, stop_at_zero=False)
    return remaining


def _to_fraction(value):
    return value if isinstance(value, F) else F(str(value))


def _quantile(sorted_vals, q):
    if not sorted_vals:
        return 0.0
    idx = q * (len(sorted_vals) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (idx - lo) * (sorted_vals[hi] - sorted_vals[lo])


def rank_intervals(order, base, local, weights, bounds):
    """Exact pairwise dominance rank envelope [best, worst] under feasible bounds."""
    out = []
    for m in order:
        orig_rank = 1 + sum(1 for o in order if base[o] > base[m])
        must_beat = 0
        can_beat = 0
        for o in order:
            if o == m:
                continue
            g_om = {g: local[g][o] - local[g][m] for g in weights}
            if min_achievable_gap(g_om, weights, bounds) > 0:
                must_beat += 1
            g_mo = {g: -d for g, d in g_om.items()}
            if min_achievable_gap(g_mo, weights, bounds) < 0:
                can_beat += 1
        out.append({
            "model": m,
            "orig_rank": orig_rank,
            "best_rank": 1 + must_beat,
            "worst_rank": 1 + can_beat,
        })
    return out


def paired_bootstrap(instances, order, n_resamples=1000, seed=42):
    """Paired bootstrap over shared per-instance 0/1 outcomes."""
    n = len(instances)
    m_count = len(order)
    if n == 0 or n_resamples <= 0:
        return None
    pat_counts = Counter(tuple(inst[2][m] for m in order) for inst in instances)
    patterns = list(pat_counts.keys())
    cum_weights = list(accumulate(pat_counts.values()))
    rng = _mulberry32(seed)

    model_scores = [[] for _ in range(m_count)]
    rank1_counts = [0] * m_count
    pair_indices = list(combinations(range(m_count), 2))
    pair_diffs = [[] for _ in pair_indices]
    pair_gt = [0] * len(pair_indices)
    pair_lt = [0] * len(pair_indices)

    for _ in range(n_resamples):
        draws = Counter(bisect_right(cum_weights, next(rng) * n) for _ in range(n))
        totals = [0] * m_count
        for pid, mult in draws.items():
            pat = patterns[pid]
            for mi in range(m_count):
                if pat[mi]:
                    totals[mi] += mult
        best_tot = max(totals)
        for mi, tot in enumerate(totals):
            model_scores[mi].append(tot / n)
            if tot == best_tot:
                rank1_counts[mi] += 1
        for pi, (i, j) in enumerate(pair_indices):
            ti, tj = totals[i], totals[j]
            pair_diffs[pi].append((ti - tj) / n)
            if ti > tj:
                pair_gt[pi] += 1
            elif tj > ti:
                pair_lt[pi] += 1

    models_out = {}
    for mi, m in enumerate(order):
        vals = sorted(model_scores[mi])
        mean = sum(vals) / n_resamples
        var = sum((v - mean) ** 2 for v in vals) / max(1, n_resamples - 1)
        models_out[m] = {
            "ci95": [_quantile(vals, 0.025), _quantile(vals, 0.975)],
            "se": math.sqrt(var),
            "p_rank1": rank1_counts[mi] / n_resamples,
        }

    pairs_out = []
    for pi, (i, j) in enumerate(pair_indices):
        dvals = sorted(pair_diffs[pi])
        pairs_out.append([
            order[i],
            order[j],
            _quantile(dvals, 0.025),
            _quantile(dvals, 0.975),
            pair_gt[pi] / n_resamples,
            pair_lt[pi] / n_resamples,
        ])

    return {
        "resamples": n_resamples,
        "seed": seed,
        "models": models_out,
        "pairs": pairs_out,
    }


def edit_distances(instances, order, include_ids=False):
    """Exact item-weighted deletions and replacements with arbitrary binary outcomes."""
    rows, n = [], len(instances)
    for a,b in combinations(order, 2):
        wins = [tid for tid, _, row in instances if row[a] > row[b]]
        losses = sum(row[b] > row[a] for _, _, row in instances)
        gap = len(wins) - losses
        if gap == 0:
            continue
        # Deleting a win lowers the gap by one. Keep the remainder nonempty.
        reverse = gap+1 if losses else None
        row = dict(leader=a, challenger=b, gap=gap, leader_only=len(wins),
                   challenger_only=losses, delete_tie=gap if gap<n else None,
                   delete_reverse=reverse, replace_tie=(gap+1)//2,
                   replace_reverse=gap//2+1)
        if include_ids:
            row["leader_only_ids"] = wins
        rows.append(row)
    return rows


def grouping_summary(field, r):
    curve = stability_curve(r, (F(1,20),))
    point = curve["points"][0]
    costs = [m[3] for m in r["margins"] if m[4]=="reversible"]
    return dict(field=field, groups=len(r["sizes"]), smallest=min(r["sizes"].values()),
                equal_flips=len(r["scenarios"][1]["flips"]),
                min_tv_pct=pct(min(costs)) if costs else None,
                v5_pct=pct(point["ratio"]) if curve["total_non_tied"] else None)


def audit(path, min_ratio=None, max_ratio=None, locked=(), bootstrap=1000, seed=42,
          retain_pairs=False, group_by=None, edits=False, edit_ids=False):
    """Audit one CSV. With multiple group fields the first is the primary view."""
    if isinstance(group_by, str):
        group_by = group_by.split(",")
    fields = tuple(g.strip() for g in (group_by or ()))
    if len(fields) != len(set(fields)) or not all(fields):
        raise ValueError("Grouping fields must be distinct and nonempty")
    if len(fields)>1 and locked:
        raise ValueError("Use --lock with a single grouping only. Labels differ across partitions.")
    # Project every partition from the same snapshot even if the file changes.
    snapshot = Path(path).read_bytes().decode("utf-8-sig") if fields else None
    views = []
    for field in fields or (None,):
        view = _audit(path, min_ratio, max_ratio, locked, 0 if views else bootstrap,
                      seed, retain_pairs, fields, field, (edits or edit_ids) and not views,
                      edit_ids, snapshot)
        if views:
            # The pooled paired bootstrap does not depend on group memberships.
            view["bootstrap"] = views[0]["bootstrap"]
        views.append(view)
    primary = views[0]
    if fields:
        primary["groupings"] = [grouping_summary(f,r) for f,r in zip(fields,views)]
        primary["alternatives"] = views[1:]
    return primary


def _audit(path, min_ratio, max_ratio, locked, bootstrap, seed, retain_pairs,
           fields, field, edits, edit_ids, snapshot):
    if bootstrap < 0:
        raise ValueError("bootstrap must be >= 0")
    kind = "instances" if fields else _csv_kind(path)
    if fields or kind == "instances":
        models, sizes, counts, instances = read_instances(path, fields, field, snapshot)
        kind = "instances"
    else:
        models, sizes, counts = read_counts(path)
        instances = None
    min_r = None if min_ratio is None else _to_fraction(min_ratio)
    max_r = None if max_ratio is None else _to_fraction(max_ratio)
    if min_r is not None and not (0 <= min_r <= 1):
        raise ValueError("min_ratio must be between 0 and 1")
    if max_r is not None and max_r < 1:
        raise ValueError("max_ratio must be >= 1")
    locked_set = set(locked)
    unknown = locked_set - set(sizes)
    if unknown:
        raise ValueError(f"Unknown locked group(s): {', '.join(sorted(unknown))}")

    total = sum(sizes.values())
    w = {g: F(n, total) for g, n in sizes.items()}
    bounds = {
        g: (w[g], w[g]) if g in locked_set else (
            F(0) if min_r is None else max(F(0), min_r * w[g]),
            F(1) if max_r is None else min(F(1), max_r * w[g]),
        )
        for g in sizes
    }
    local = {g: {m: F(v, sizes[g]) for m, v in row.items()} for g, row in counts.items()}
    solved = {m: sum(row[m] for row in counts.values()) for m in models}
    base = {m: F(solved[m], total) for m in models}
    order = sorted(models, key=base.get, reverse=True)
    pairs = list(combinations(order, 2))
    equal = {m: sum(row[m] for row in local.values())/len(sizes) for m in models}
    scenarios, thresholds, margins = [], [], []

    def scenario(name, scores):
        flips = [(a,b) for a,b in pairs if base[a] > base[b] and scores[a] < scores[b]]
        scenarios.append(dict(name=name, scores=scores, flips=flips))

    scenario("task_weighted", base)
    scenario("equal_groups", equal)
    for g, n in sizes.items():
        other = {m: F(solved[m]-counts[g][m], total-n) for m in models}
        scenario("omit:"+g, other)
        for a,b in pairs:
            x, y = local[g][a]-local[g][b], other[a]-other[b]
            if x*y < 0:
                below, above = (a,b) if y > 0 else (b,a)
                thresholds.append((g, w[g], y/(y-x), below, above))

    for a,b in pairs:
        gaps = {g: local[g][a]-local[g][b] for g in sizes}
        if base[a] == base[b]:
            cost, moves, status = F(0), [], "already_tied"
        else:
            cost, moves = margin(gaps, w, bounds)
            best_gap = min_achievable_gap(gaps, w, bounds)
            if min(gaps.values()) > 0:
                status = "dominant"
            elif cost is None:
                status = "infeasible"
            elif best_gap < 0:
                status = "reversible"
            else:
                status = "tie_only"
        margins.append((a,b,base[a]-base[b],cost,status,moves))
    intervals = rank_intervals(order, base, local, w, bounds)
    boot = paired_bootstrap(instances, order, n_resamples=bootstrap, seed=seed) if (instances is not None and bootstrap > 0) else None
    constraints = {
        "min_ratio": None if min_r is None else float(min_r),
        "max_ratio": None if max_r is None else float(max_r),
        "locked": sorted(locked_set),
    }
    extra = {}
    if edits:
        if instances is None:
            raise ValueError("Minimum edits require paired binary observations")
        extra["edits"] = edit_distances(instances, order, edit_ids)
    if retain_pairs:
        if instances is None:
            raise ValueError("Joint analysis requires per-instance task_id,group,model1,model2,... binary CSV")
        # Keep outcome vectors in ranked model order without identifiers or row order.
        strata = {g: [] for g in sizes}
        for _, g, outcomes in instances:
            strata[g].append("".join(str(outcomes[m]) for m in order))
        extra["strata"] = {g: sorted(rows) for g, rows in strata.items()}
    return dict(**extra, unit="units" if kind == "units" else "tasks", models=order, sizes=sizes, local=local, scenarios=scenarios,
                thresholds=thresholds, margins=margins, constraints=constraints,
                rank_intervals=intervals, bootstrap=boot)


def _mulberry32(seed):
    """Match the report's uint32 stream, including wraparound."""
    mask = 0xffffffff
    while True:
        seed = (seed + 0x6D2B79F5) & mask
        r = ((seed ^ (seed >> 15)) * (1 | seed)) & mask
        r ^= (r + (r ^ (r >> 7)) * (61 | r)) & mask
        yield (r ^ (r >> 14)) / 4294967296


def _draw_mix(w, low, high, free, budget, rng, law="uniform"):
    # Independent relative offsets, centered so the direction sums to zero.
    if len(free) < 2 or not budget:
        return w
    d = [0.0] * len(w)
    mean = mass = 0.0
    for i in free:
        d[i] = next(rng)
        mean += w[i] * d[i]
        mass += w[i]
    limit, norm = math.inf, 0.0
    for i in free:
        d[i] = w[i] * (d[i] - mean / mass)
        norm += abs(d[i])
        if d[i]:
            edge = high[i] if d[i] > 0 else low[i]
            limit = min(limit, (edge - w[i]) / d[i])
    u = next(rng)
    if law == "center":
        u = 1 - math.sqrt(1-u)
    elif law == "edge":
        u = math.sqrt(u)
    radius = u * min(limit, 2 * budget / norm) if norm > 1e-15 else 0
    return [v + radius * delta for v, delta in zip(w, d)]


def _frequency(count, draws):
    p = count / draws
    z = 1.96
    center = p + z*z/(2*draws)
    half = z * math.sqrt((p*(1-p) + z*z/(4*draws))/draws)
    scale = 1 + z*z/draws
    return dict(count=count, probability=p,
                ci95=[0 if not count else (center-half)/scale,
                      1 if count == draws else (center+half)/scale])


def _stratified_scores(strata, w, mix, rng, model_count):
    original = [0.0] * model_count
    shifted = [0.0] * model_count
    for rows, weight, new_weight in zip(strata, w, mix):
        n = len(rows)
        # One common row index for all models preserves paired dependence.
        counts = Counter(rows[int(next(rng)*n)] for _ in range(n))
        totals = [0]*model_count
        for pattern, count in counts.items():
            for j, bit in enumerate(pattern):
                if bit == "1":
                    totals[j] += count
        for j, count in enumerate(totals):
            original[j] += weight * (count/n)
            shifted[j] += new_weight * (count/n)
    return original, shifted


def simulate(result, draws=10000, budget=0.05, seed=42, joint=False, law="uniform"):
    """Bounded radial draws with optional within-group paired resampling."""
    if law not in LAWS:
        raise ValueError("Unknown radial law")
    if type(draws) is not int or not 1 <= draws <= 1000000:
        raise ValueError("draws must be an integer from 1 to 1000000")
    if not 0 <= budget <= 1 or type(seed) is not int or not 0 <= seed <= 0xffffffff:
        raise ValueError("TV budget must be in [0,1] and seed an unsigned 32-bit integer")
    c, names = result["constraints"], result["models"]
    groups = sorted(result["sizes"], key=lambda g: g.encode("utf-16-be"))
    total = sum(result["sizes"].values())
    w = [result["sizes"][g] / total for g in groups]
    low = [(c["min_ratio"] or 0)*v for v in w]
    high = [min(1, c["max_ratio"]*v) if c["max_ratio"] else 1 for v in w]
    free = [i for i, g in enumerate(groups) if g not in c["locked"]]
    rates = [[float(result["local"][g][m]) for g in groups] for m in names]
    base = result["scenarios"][0]["scores"]
    pairs = [(i,j) for i,j in combinations(range(len(names)), 2)
             if base[names[i]] > base[names[j]]]
    def record(hits, scores):
        changed = False
        for k, (i,j) in enumerate(pairs):
            if scores[j] - scores[i] > 1e-12:
                hits[k] += 1
                changed = True
        hits[-1] += changed

    def stats(hits):
        return dict(any_flip=_frequency(hits[-1], draws) if pairs else None,
                    pairs=[dict(a=names[i], b=names[j], **_frequency(hits[k], draws))
                           for k,(i,j) in enumerate(pairs)])

    hits = [0]*(len(pairs)+1)
    rng = _mulberry32(seed)
    if joint:
        if not result.get("strata"):
            raise ValueError("Use audit(..., retain_pairs=True) with paired binary data")
        strata = [result["strata"][g] for g in groups]
        resample_seed = seed ^ 0x9E3779B9
        sample_rng = _mulberry32(resample_seed)
        sampled, combined = hits.copy(), hits.copy()
    for _ in range(draws if pairs else 0):
        mix = _draw_mix(w, low, high, free, budget, rng, law)
        record(hits, [sum(x*y for x,y in zip(mix, row)) for row in rates])
        if joint:
            original, shifted = _stratified_scores(strata, w, mix, sample_rng, len(names))
            record(sampled, original)
            record(combined, shifted)
    output = dict(method="relative-radial-v1", law=law, draws=draws, budget=budget, seed=seed,
                  constraints=c, **stats(hits))
    if joint:
        output.update(resampling="paired-within-group-v1", resample_seed=resample_seed,
                      singleton_groups=[g for g in groups if result["sizes"][g] == 1],
                      sampling=stats(sampled), joint=stats(combined))
    return output


def pct(value):
    return "" if value is None else round(100*float(value), 6)


def stability_curve(result, epsilons=(F(1, 100), F(5, 100), F(10, 100), F(20, 100))):
    """Compute share of originally non-tied pairs reversible below each TV budget."""
    non_tied = [m for m in result["margins"] if m[4] != "already_tied"]
    denom = len(non_tied)
    points = []
    for raw_eps in epsilons:
        eps = raw_eps if isinstance(raw_eps, F) else F(str(raw_eps))
        rev = sum(1 for m in non_tied if m[4] == "reversible" and m[3] is not None and m[3] < eps)
        ratio = F(rev, denom) if denom else F(0)
        points.append({"epsilon": eps, "reversible": rev, "ratio": ratio})
    return {"total_non_tied": denom, "points": points}


def export(result, destination, lang="zh", presets=None):
    if lang not in ("zh", "en"):
        raise ValueError("lang must be 'zh' or 'en'")
    folder = Path(destination)
    folder.mkdir(exist_ok=True, parents=True)
    models = result["models"]
    write_design(result, folder)

    def write(name, header, rows):
        with (folder/name).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)

    for name, columns in (
        ("edits", ["leader","challenger","gap","leader_only","challenger_only","delete_tie",
                   "delete_reverse","replace_tie","replace_reverse"]),
        ("divergences", ["model_a","model_b","status","tv","kl_nats","pearson_chi2"]),
        ("groupings", ["field","groups","smallest","equal_flips","min_tv_pct","v5_pct"]),
    ):
        path = folder/(name+".csv")
        if name not in result and path.is_file():
            with path.open(encoding="utf-8-sig", errors="replace") as fh:
                header = fh.readline(512).rstrip()
            if header in (",".join(columns), ",".join(columns+["leader_only_ids"])):
                i = 1
                while (folder/f"{name}.previous.{i}.csv").exists():
                    i += 1
                path.rename(folder/f"{name}.previous.{i}.csv")
        if name in result:
            if name == "edits" and any("leader_only_ids" in x for x in result[name]):
                columns.append("leader_only_ids")
            write(name+".csv", columns, ([json.dumps(row[k], ensure_ascii=False)
                  if k=="leader_only_ids" else row[k] for k in columns] for row in result[name]))

    write("scores.csv", ["scenario","strict_reversals",*models],
          ([s["name"],len(s["flips"]),*[pct(s["scores"][m]) for m in models]]
           for s in result["scenarios"]))
    write("thresholds.csv", ["group","current_pct","tie_pct","wins_below","wins_above"],
          ((g,pct(w),pct(t),a,b) for g,w,t,a,b in result["thresholds"]))
    write("margins.csv", ["model_a","model_b","gap_pp","min_tv_pct","status","moves_pct"],
          ((a,b,pct(gap),pct(cost),status,json.dumps([(g,h,pct(x)) for g,h,x in moves],
           ensure_ascii=False)) for a,b,gap,cost,status,moves in result["margins"]))
    boot = result.get("bootstrap")
    # Never remove unidentified files, including reports edited by hand.
    # Archive a prior MixAudit export when the new run has no paired data.
    old = folder / "bootstrap.csv"
    if boot is None and old.is_file():
        with old.open(encoding="utf-8-sig", errors="replace") as f:
            signature = f.readline(512).rstrip()
        if signature == "model,score_pct,ci95_low_pct,ci95_high_pct,se_pp,p_rank1_pct":
            archive = folder / "bootstrap.previous.csv"
            index = 1
            while archive.exists():
                archive = folder / f"bootstrap.previous.{index}.csv"
                index += 1
            old.rename(archive)
            print(f"Archived previous bootstrap results: {archive}")
        else:
            print(f"Warning: existing {old} is unrelated to this run. Left unchanged.")
    if boot is not None:
        base_scores = result["scenarios"][0]["scores"]
        write("bootstrap.csv", ["model", "score_pct", "ci95_low_pct", "ci95_high_pct", "se_pp", "p_rank1_pct"],
              ((m, pct(base_scores[m]), pct(boot["models"][m]["ci95"][0]),
                pct(boot["models"][m]["ci95"][1]), pct(boot["models"][m]["se"]),
                pct(boot["models"][m]["p_rank1"])) for m in models))
    simulation = result.get("simulation")
    sim_path = folder / "simulation.json"
    if not simulation and sim_path.is_file():
        try:
            previous = json.loads(sim_path.read_text(encoding="utf-8"))
        except ValueError:
            previous = None
        if isinstance(previous, dict) and previous.get("method") == "relative-radial-v1":
            i = 1
            while (folder / f"simulation.previous.{i}.json").exists():
                i += 1
            sim_path.rename(folder / f"simulation.previous.{i}.json")
            print("Archived previous simulation results")
    if simulation:
        sim_path.write_text(json.dumps(simulation, indent=2) + "\n", encoding="utf-8")
    template = (DATA / "report.html").read_text(encoding="utf-8")
    payload = {**result, "lang": lang}
    if "certificate" in result:
        payload["card"] = certificate_files(result["certificate"])["certificate.svg"]
    if presets:
        payload["presets"] = presets
    data = json.dumps(payload, default=float, ensure_ascii=True).replace("<", "\\u003c")
    (folder/"index.html").write_text(template.replace("/*DATA*/", json.dumps(data)), encoding="utf-8")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["batch"]:
        return batch(argv[1:], DATA, __version__, audit, simulate, export)
    if argv[:1] == ["audit"]:
        argv = argv[1:]
    parser = argparse.ArgumentParser(description=__doc__, prog="mixaudit [audit]", epilog="See mixaudit batch --help for multi-dataset experiments.")
    parser.add_argument("--version", action="version", version="mixaudit " + __version__)
    parser.add_argument("--paper", action="store_true",
                        help="Export tables, figures, citation and reproducibility metadata for the primary CSV")
    parser.add_argument("csv", nargs="?", type=Path,
                        default=None)
    parser.add_argument("-o","--out",default="mix-report")
    parser.add_argument("--lang", choices=("zh", "en"), default="zh",
                        help="Initial report UI language (zh or en)")
    parser.add_argument("--min-ratio", type=float, default=None,
                        help="Lower weight multiplier per group (e.g. 0.5)")
    parser.add_argument("--max-ratio", type=float, default=None,
                        help="Upper weight multiplier per group (e.g. 2.0)")
    parser.add_argument("--lock", action="append", default=[], dest="locked",
                        help="Lock a group's weight at its original share (repeatable)")
    parser.add_argument("--bootstrap", type=int, default=1000,
                        help="Paired bootstrap resamples for per-instance CSV (0 to disable)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed for paired bootstrap")
    parser.add_argument("--primary-label", default=None,
                        help="Display label for the primary dataset when using --bundle")
    parser.add_argument("--bundle", action="append", default=[],
                        help="Additional preset dataset in LABEL=PATH form (repeatable)")
    parser.add_argument("--open", dest="open_browser", action="store_true",
                        help="Open the generated index.html in the default browser")
    parser.add_argument("--group-by", help="Comma-separated group columns between task_id and models")
    parser.add_argument("--edits", action="store_true", help="Compute exact pairwise item edit counts")
    parser.add_argument("--edit-ids", action="store_true", help="Include leader-only task IDs in edits CSV and HTML")
    parser.add_argument("--robustness-ci", type=int, metavar="N", help="Paired within-group bootstrap draws for TV, V(5%%) and KL")
    parser.add_argument("--allocate", type=int, metavar="BUDGET", help="Optimize an integer budget for a new benchmark")
    parser.add_argument("--min-per-group", type=int, default=2, help="Minimum new items per group")
    parser.add_argument("--costs", type=Path, help="JSON object of per-group integer costs (default 1)")
    parser.add_argument("--certificate", action="store_true", help="Export a scoped 5%% TV stability certificate")
    parser.add_argument("--joint", action="store_true",
                        help="Compare sampling, reweighting and both (binary CSV, default 1000 draws)")
    parser.add_argument("--divergences", action="store_true", help="Export minimum KL and Pearson chi-square tie costs")
    parser.add_argument("--law", choices=LAWS, default="uniform", help="Distribution of distance along each feasible ray")
    parser.add_argument("--simulate", type=int, metavar="N", help="Monte Carlo draws for the primary dataset")
    parser.add_argument("--tv-budget", type=float, default=0.05, help="simulation TV cap in [0,1] (default 0.05)")
    args = parser.parse_args(argv)
    need_pairs = args.allocate is not None or args.robustness_ci is not None
    if args.allocate is None and (args.costs or args.min_per_group!=2):
        parser.error("--costs and --min-per-group require --allocate")
    if args.csv is None:
        example = "swebench_instances.csv" if need_pairs or args.joint or args.edits or args.edit_ids else "swebench.csv"
        if args.group_by:
            example = "swebench_groupings.csv"
        args.csv = DATA / "examples" / example
    if (args.joint or args.law != "uniform") and args.simulate is None:
        args.simulate = 1000
    try:
        protected = ["index.html", "scores.csv", "thresholds.csv", "margins.csv", "bootstrap.csv", "simulation.json"]
        protected.extend(["groupings.csv", "edits.csv", "divergences.csv"])
        if args.paper:
            protected.extend(["paper/robustness_ci.tex","paper/allocation.tex","paper/divergences.tex","paper/joint.tex","paper/edits.tex","paper/groupings.tex"])
            protected.extend("paper/" + name for name in mixaudit_paper.FILES)
        inputs = [args.csv] + [Path(spec.partition("=")[2].strip()) for spec in args.bundle if "=" in spec]
        if args.costs:
            inputs.append(args.costs)
        design = Path(args.out)/"design"
        if design.exists():
            if any(design.resolve() in src.resolve().parents for src in inputs):
                parser.error("Choose another output folder to preserve inputs inside design/")
            if (need_pairs or args.certificate) and not managed_design(design):
                parser.error("Choose a different output directory to preserve existing design/")
        targets = [Path(args.out)/name for name in protected]
        if any(src.resolve() == dst.resolve() or
               (src.exists() and dst.exists() and src.samefile(dst))
               for src in inputs for dst in targets):
            parser.error("Choose a different output folder to preserve your input")
        r = audit(args.csv, min_ratio=args.min_ratio, max_ratio=args.max_ratio,
                  locked=args.locked, bootstrap=args.bootstrap, seed=args.seed, retain_pairs=args.joint or need_pairs,
                  group_by=args.group_by, edits=args.edits, edit_ids=args.edit_ids)
        if args.divergences:
            r["divergences"] = divergences(r)
        if args.simulate is not None:
            r["simulation"] = simulate(r, args.simulate, args.tv_budget, args.seed, joint=args.joint, law=args.law)
            event = r["simulation"]["any_flip"]
            if args.joint:
                sim = r["simulation"]
                for label, part in [("Sampling", sim["sampling"]), ("Joint", sim["joint"])]:
                    item = part["any_flip"]
                    print(label + " P(any strict reversal):", "N/A" if item is None else format(item["probability"], ".2%"))
                if sim["singleton_groups"]:
                    print("No within-group variation for singletons:", ", ".join(sim["singleton_groups"]))
            print("Reweighting P(any strict reversal):", "N/A" if event is None else f"{event['probability']:.2%}")
        elif args.tv_budget != 0.05:
            parser.error("--tv-budget requires --simulate")
        if args.robustness_ci is not None:
            r["robustness_ci"] = robustness_ci(r,args.robustness_ci,args.seed)
        if args.allocate is not None:
            costs = json.loads(args.costs.read_text(encoding="utf-8-sig")) if args.costs else {}
            r["allocation"] = allocate(r,args.allocate,args.min_per_group,costs)
            print("Estimated mean paired variance reduction:", format(r["allocation"]["estimated_reduction"],".2%"))
        if args.certificate:
            field = r["groupings"][0]["field"] if r.get("groupings") else None
            r["certificate"] = certificate(r,args.csv,__version__,field)
        if need_pairs and not args.joint:
            for view in [r,*r.get("alternatives",[])]:
                view.pop("strata",None)
        presets = None
        if args.bundle:
            primary_lbl = args.primary_label or args.csv.stem
            presets = [{"label": primary_lbl, "primary": True}]
            for spec in args.bundle:
                if "=" not in spec:
                    raise ValueError(f"Expected LABEL=PATH for --bundle, got {spec!r}")
                lbl, b_path = spec.split("=", 1)
                lbl = lbl.strip()
                b_path = b_path.strip()
                if not lbl or not b_path:
                    raise ValueError(f"Expected non-empty LABEL=PATH for --bundle, got {spec!r}")
                b_res = audit(Path(b_path), min_ratio=args.min_ratio, max_ratio=args.max_ratio,
                              bootstrap=args.bootstrap, seed=args.seed)
                presets.append({"label": lbl, "data": b_res})
        for item in r.get("groupings", []):
            print("Grouping:", item)
        if "edits" in r:
            possible = [v["delete_reverse"] for v in r["edits"] if v["delete_reverse"]]
            print("Minimum deletions for a strict reversal:", min(possible) if possible else "N/A")
        export(r, args.out, lang=args.lang, presets=presets)
        if args.paper:
            paper_dir = Path(args.out) / "paper"
            mixaudit_paper.write(r, stability_curve(r), args.csv, paper_dir, __version__)
            print("Paper materials:", paper_dir.resolve())
    except (ValueError, OSError, csv.Error) as e:
        parser.error(str(e))
    report_path = (Path(args.out)/"index.html").resolve()
    print(f"{sum(r['sizes'].values())} {r['unit']} | {len(r['sizes'])} groups | {len(r['models'])} models")
    c_info = r["constraints"]
    c_parts = []
    if c_info["min_ratio"] is not None:
        c_parts.append(f"min_ratio={c_info['min_ratio']}")
    if c_info["max_ratio"] is not None:
        c_parts.append(f"max_ratio={c_info['max_ratio']}")
    if c_info["locked"]:
        c_parts.append(f"locked={','.join(c_info['locked'])}")
    if c_parts:
        print("Constraints:", ", ".join(c_parts))
    print("Equal-weight reversals:", len(r["scenarios"][1]["flips"]))
    reversible = [m for m in r["margins"] if m[4] == "reversible" and m[3] is not None]
    if reversible:
        a, b, _, cost, _, _ = min(reversible, key=lambda m: m[3])
        print(f"Most fragile pair: {a} vs {b} ({100*float(cost):.4f}% min TV)")
    sc = stability_curve(r, (F(5, 100),))
    if sc["total_non_tied"] > 0:
        pt = sc["points"][0]
        print(f"Stability V(5%): {100*float(pt['ratio']):.1f}% ({pt['reversible']}/{sc['total_non_tied']} pairs)")
    if r.get("bootstrap") is not None:
        print(f"Bootstrap: {r['bootstrap']['resamples']} paired resamples (seed={r['bootstrap']['seed']})")
    print("Report:", report_path)
    if args.open_browser:
        webbrowser.open(report_path.as_uri())


if __name__ == "__main__":
    main()
