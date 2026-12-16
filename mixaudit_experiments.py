"""Bounded divergence projections and offline benchmark experiments."""
import argparse
import csv
import hashlib
import html
import json
import math
import tempfile
from fractions import Fraction
from pathlib import Path

LAWS = ("uniform", "center", "edge")
BENCHMARKS = ("swebench_instances", "mmlu_pro", "mmlu", "bbh", "evalperf_humaneval",
              "mgsm", "mmmu", "livecodebench", "livecodebench_time", "swebench_multilingual")


def _projection(p, gap, low, high, boundary, kl):
    """Minimize a separable divergence on sum(q)=1 and gap.q=0."""
    # The minimum-gap face fills lower gaps first. Within its cutoff
    # block proportional weights minimize both divergences by convexity.
    remaining = 1 - math.fsum(low)
    ordered = sorted(set(gap))
    q = list(low)
    for cutoff in ordered:
        ids = [i for i,g in enumerate(gap) if g == cutoff and low[i]<high[i]]
        room = math.fsum(high[i]-low[i] for i in ids)
        if remaining > room + 1e-14 or not ids:
            for i in ids:
                q[i] = high[i]
            remaining -= room
            continue
        factor = (remaining + math.fsum(low[i] for i in ids))/math.fsum(p[i] for i in ids)
        for i in ids:
            q[i] = min(high[i], max(low[i], p[i]*factor))
        break
    if boundary:
        return q

    # Center at the cutoff so large dual multipliers do not cancel.
    offsets = [g-cutoff for g in gap]
    def tilted(beta):
        shifts = [beta*g for g in offsets]
        left, right = min(shifts), max(shifts)
        for _ in range(58):
            alpha = (left+right)*.5
            for i,x in enumerate(shifts):
                d = alpha-x
                raw = p[i]*(math.exp(min(700,d)) if kl else 1+d)
                q[i] = max(low[i],min(high[i],raw))
            err = math.fsum(q)-1
            if abs(err)<2e-15:
                break
            if err>0:
                right = alpha
            else:
                left = alpha
        return math.fsum(x*y for x,y in zip(q,gap))

    lo, hi = 0., 1.
    for _ in range(64):
        if tilted(hi)<=0:
            break
        hi *= 2
    for _ in range(56):
        beta = (lo+hi)*.5
        if tilted(beta)>0:
            lo = beta
        else:
            hi = beta
    if abs(math.fsum(q)-1)>1e-9 or abs(math.fsum(x*y for x,y in zip(q,gap)))>1e-9:
        raise ValueError("Divergence solver did not reach a feasible tie")
    return q


def divergences(result):
    """Minimum KL(q||p) in nats and Pearson chi-square(q||p) for each pair."""
    groups = list(result["sizes"])
    total = sum(result["sizes"].values())
    p = [result["sizes"][g]/total for g in groups]
    c = result["constraints"]
    low = [v if g in c["locked"] else v*(c["min_ratio"] or 0) for g,v in zip(groups,p)]
    high = [v if g in c["locked"] else min(1,v*c["max_ratio"]) if c["max_ratio"] else 1
            for g,v in zip(groups,p)]
    rows = []
    for a,b,_,tv,status,_ in result["margins"]:
        kl = chi = None
        if status == "already_tied":
            kl = chi = 0.
        elif status in ("reversible","tie_only"):
            gap = [float(result["local"][g][a]-result["local"][g][b]) for g in groups]
            q = _projection(p,gap,low,high,status=="tie_only",True)
            kl = max(0., math.fsum(x*math.log(x/y) for x,y in zip(q,p) if x>0))
            q = _projection(p,gap,low,high,status=="tie_only",False)
            chi = math.fsum((x-y)**2/y for x,y in zip(q,p))
        rows.append(dict(model_a=a,model_b=b,status=status,tv=float(tv) if tv is not None else None,
                         kl_nats=kl,pearson_chi2=chi))
    return rows


def batch(argv, data, version, audit, simulate, export):
    parser = argparse.ArgumentParser(prog="mixaudit batch", description="Compare independent CSV snapshots.")
    parser.add_argument("files", nargs="*", type=Path, help="CSV files (default: ten bundled views)")
    parser.add_argument("-o","--out", type=Path, default=Path("mix-batch"))
    parser.add_argument("--laws", nargs="+", choices=LAWS, default=list(LAWS))
    parser.add_argument("--simulate", type=int, default=1000, metavar="DRAWS")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tv-budget", type=float, default=.05)
    parser.add_argument("--min-ratio", type=float)
    parser.add_argument("--max-ratio", type=float)
    parser.add_argument("--lang", choices=("en","zh"),default="en")
    args = parser.parse_args(argv)
    paths = args.files or [data/"examples"/(name+".csv") for name in BENCHMARKS]
    if len(set(args.laws)) != len(args.laws):
        parser.error("Specify each law once")
    rows = []
    try:
        if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
            parser.error("Choose a new or empty batch directory")
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
            folder = Path(tmp)/"batch"
            for idx,path in enumerate(paths,1):
                r = audit(path,min_ratio=args.min_ratio,max_ratio=args.max_ratio,bootstrap=0)
                r["divergences"] = divergences(r)
                sub = folder/f"run-{idx:02d}"
                sims = {law:simulate(r,args.simulate,args.tv_budget,args.seed,law=law) for law in args.laws}
                r["simulation"] = sims[args.laws[0]]
                export(r,sub,lang=args.lang)
                (sub/"laws.json").write_text(json.dumps(sims,indent=2),encoding="utf-8")
                eligible = [x for x in r["divergences"] if x["status"]!="already_tied"]
                rev = [x for x in eligible if x["status"]=="reversible"]
                row = dict(dataset=path.stem,report=sub.name+"/index.html",groups=len(r["sizes"]),
                           models=len(r["models"]),pairs=len(eligible),
                           reversible=sum(m[4]=="reversible" and m[3]<Fraction(str(args.tv_budget))
                                          for m in r["margins"]))
                for key in ("tv","kl_nats","pearson_chi2"):
                    row["min_"+key] = min((x[key] for x in rev), default=None)
                for law, sim in sims.items():
                    row["p_"+law] = sim["any_flip"]["probability"] if sim["any_flip"] else None
                row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                rows.append(row)
                print(f"{idx}/{len(paths)} {path.name}")
            with (folder/"summary.csv").open("w",encoding="utf-8-sig",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            meta = dict(version=version,draws=args.simulate,seed=args.seed,tv_budget=args.tv_budget,
                        min_ratio=args.min_ratio,max_ratio=args.max_ratio,laws=args.laws,results=rows)
            (folder/"summary.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
            (folder/"index.html").write_text(_page(meta,args.lang=="zh"),encoding="utf-8")
            folder.replace(args.out)
    except (OSError,ValueError,csv.Error) as exc:
        parser.error(str(exc))
    print("Batch report:", (args.out/"index.html").resolve())


def _page(meta, zh):
    title = "多基准敏感性实验" if zh else "Benchmark sensitivity"
    heads = (["数据集","分组","模型","可反转 / 非并列"] if zh else
             ["Dataset","Groups","Models","Reversible / non-tied"])
    heads += ["Min TV","Min KL","Min χ²"]
    heads += [({"uniform":"均匀","center":"偏小","edge":"偏大"}[x] if zh else x.title()) for x in meta["laws"]]
    heads += ["导出" if zh else "Files"]
    body = []
    for row in meta["results"]:
        values = [f'<a href="{row["report"]}">{html.escape(row["dataset"])}</a>',
                  row["groups"],row["models"],f'{row["reversible"]} / {row["pairs"]}']
        for k in ("min_tv","min_kl_nats","min_pearson_chi2"):
            values.append("—" if row[k] is None else f"{row[k]:.5g}")
        for law in meta["laws"]:
            p = row["p_"+law]
            values.append("—" if p is None else f"{p:.2%}")
        sub = row["report"].split("/")[0]
        values.append(f'<a href="{sub}/divergences.csv">CSV</a> · <a href="{sub}/laws.json">JSON</a>')
        body.append("<tr>"+"".join(f"<td>{v}</td>" for v in values)+"</tr>")
    note = ("各散度最小值分别取自可反转模型对，单位不同。末列为各分布下至少一对反转的频率。模型集合和分组方式不同，请勿直接排名。" if zh else
            "Minima are taken independently over reversible pairs on different scales. Law columns show the frequency of any flip. Model sets and partitions differ across views.")
    labels = ("偏小、均匀和偏大表示沿可行方向抽取距离的不同分布。"
              if zh else "Center favors shorter distances and Edge favors longer ones.")
    return f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{title}</title><style>body{{background:#f4f8fb;color:#143047;font:16px/1.5 system-ui;margin:5%}}
div{{overflow:auto}}table{{background:white;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
td,th{{text-align:right;padding:12px;white-space:nowrap;border-bottom:1px solid #dce5ec}}
td:first-child,th:first-child{{text-align:left}}th{{background:#12334b;color:white}}
a{{color:#006e67}}tr:hover{{background:#ebf6f3}}</style>
<strong>MixAudit {meta['version']}</strong><h1>{title}</h1>
<p>TV ≤ {meta['tv_budget']:.4%} · N = {meta['draws']} · Seed {meta['seed']} ·
<a href="summary.csv">CSV</a> · <a href="summary.json">JSON</a></p>
<div><table><tr>{''.join('<th>'+h+'</th>' for h in heads)}</tr>{''.join(body)}</table></div><p>{note} {labels}</p>"""
