"""Audit accuracy rankings under changes in group composition. Python 3.9+."""
import argparse
import csv
import json
import webbrowser
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path


def read_counts(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = [s.strip() for s in next(reader, [])]
        if len(header) < 4 or header[1] != "tasks":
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


def audit(path, min_ratio=None, max_ratio=None, locked=()):
    models, sizes, counts = read_counts(path)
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
    constraints = {
        "min_ratio": None if min_r is None else float(min_r),
        "max_ratio": None if max_r is None else float(max_r),
        "locked": sorted(locked_set),
    }
    return dict(models=order, sizes=sizes, local=local, scenarios=scenarios,
                thresholds=thresholds, margins=margins, constraints=constraints)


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


def export(result, destination, lang="zh"):
    if lang not in ("zh", "en"):
        raise ValueError("lang must be 'zh' or 'en'")
    folder = Path(destination)
    folder.mkdir(exist_ok=True, parents=True)
    models = result["models"]

    def write(name, header, rows):
        with (folder/name).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)

    write("scores.csv", ["scenario","strict_reversals",*models],
          ([s["name"],len(s["flips"]),*[pct(s["scores"][m]) for m in models]]
           for s in result["scenarios"]))
    write("thresholds.csv", ["group","current_pct","tie_pct","wins_below","wins_above"],
          ((g,pct(w),pct(t),a,b) for g,w,t,a,b in result["thresholds"]))
    write("margins.csv", ["model_a","model_b","gap_pp","min_tv_pct","status","moves_pct"],
          ((a,b,pct(gap),pct(cost),status,json.dumps([(g,h,pct(x)) for g,h,x in moves],
           ensure_ascii=False)) for a,b,gap,cost,status,moves in result["margins"]))
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    payload = {**result, "lang": lang}
    data = json.dumps(payload, default=float, ensure_ascii=True).replace("<", "\\u003c")
    (folder/"index.html").write_text(template.replace("/*DATA*/", json.dumps(data)), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path,
                        default=Path(__file__).parent/"examples"/"swebench.csv")
    parser.add_argument("-o","--out",default="mix-report")
    parser.add_argument("--lang", choices=("zh", "en"), default="zh",
                        help="Initial report UI language (zh or en)")
    parser.add_argument("--min-ratio", type=float, default=None,
                        help="Lower weight multiplier per group (e.g. 0.5)")
    parser.add_argument("--max-ratio", type=float, default=None,
                        help="Upper weight multiplier per group (e.g. 2.0)")
    parser.add_argument("--lock", action="append", default=[], dest="locked",
                        help="Lock a group's weight at its original share (repeatable)")
    parser.add_argument("--open", dest="open_browser", action="store_true",
                        help="Open the generated index.html in the default browser")
    args = parser.parse_args(argv)
    try:
        if args.csv.resolve() in [(Path(args.out)/f).resolve() for f in
                                  ("index.html","scores.csv","thresholds.csv","margins.csv")]:
            parser.error("Choose a different output folder to preserve your input")
        r = audit(args.csv, min_ratio=args.min_ratio, max_ratio=args.max_ratio, locked=args.locked)
        export(r, args.out, lang=args.lang)
    except (ValueError, OSError, csv.Error) as e:
        parser.error(str(e))
    report_path = (Path(args.out)/"index.html").resolve()
    print(f"{sum(r['sizes'].values())} tasks | {len(r['sizes'])} groups | {len(r['models'])} models")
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
    print("Report:", report_path)
    if args.open_browser:
        webbrowser.open(report_path.as_uri())


if __name__ == "__main__":
    main()
