"""Fixed-composition paired inference and integer sample planning."""
from collections import Counter
from itertools import combinations
import csv
import hashlib
import heapq
import html
import json
import math
from pathlib import Path

from mixaudit_experiments import _projection


def _paired(result):
    if not result.get("strata"):
        raise ValueError("Use paired 0/1 CSV and audit(..., retain_pairs=True) for intervals or allocation")
    return result["strata"]


def _kl(p, gap, low, high):
    if any(low) or any(x<1 for x in high):
        q = _projection(p, gap, low, high, False, True)
        return max(0., math.fsum(x*math.log(x/y) for x,y in zip(q,p) if x))
    # Unbounded exponential tilt. Subtract the smallest gap for stability.
    shift = min(gap)
    pairs = [(w*g, g-shift) for w,g in zip(p,gap)]
    def derivative(t):
        return math.fsum(a*math.exp(-t*d) for a,d in pairs)
    lo, hi = 0., 1.
    while derivative(hi)>0:
        hi *= 2
    for _ in range(50):
        mid=(lo+hi)/2
        if derivative(mid)>0:
            lo=mid
        else:
            hi=mid
    z=math.fsum(w*math.exp(-hi*(g-shift)) for w,g in zip(p,gap))
    return max(0., hi*shift-math.log(z))


def _indicators(counts, sizes, p, low, high):
    # Counts are exact integers. Recompute order and the eligible pairs on every draw.
    total = sum(sizes)
    solved = list(map(sum, zip(*counts)))
    candidates = []
    eligible = 0
    for i,j in combinations(range(len(solved)),2):
        if solved[i]==solved[j]:
            continue
        if solved[i]<solved[j]:
            i,j=j,i
        eligible += 1
        gap=[(row[i]-row[j])/n for row,n in zip(counts,sizes)]
        if min(gap)>=0:
            continue
        order=sorted(range(len(gap)),key=gap.__getitem__)
        # Sweep transfers all the way to the minimum gap, excluding boundary ties.
        supply=[v-a for v,a in zip(p,low)]
        space=[b-v for b,v in zip(high,p)]
        left,right=0,len(order)-1
        remaining=(solved[i]-solved[j])/total
        cost=0.
        while left<right:
            a,b=order[right],order[left]
            gain=gap[a]-gap[b]
            if gain<=0:
                break
            step=min(supply[a],space[b])
            if remaining>0:
                cost+=min(step,remaining/gain)
            remaining-=step*gain
            if remaining < -1e-12:
                candidates.append((cost,gap))
                break
            space[b]-=step
            supply[a]-=step
            if not space[b]:
                left+=1
            if not supply[a]:
                right-=1
    candidates.sort(key=lambda item:item[0])
    best=None
    for cost,gap in candidates:
        # Pinsker's inequality bounds the KL cost of every feasible tie.
        if best is not None and 2*cost*cost>best+1e-12:
            break
        value=_kl(p,gap,low,high)
        best=value if best is None else min(value,best)
    return dict(min_tv=candidates[0][0] if candidates else None,
                v5=sum(.05-cost>1e-12 for cost,_ in candidates)/eligible if eligible else None,
                min_kl_nats=best)


def robustness_ci(result, draws=1000, seed=42):
    """Percentile intervals conditional on each statistic being defined."""
    from mixaudit import _mulberry32, _quantile
    strata=_paired(result)
    if type(draws) is not int or draws<2 or type(seed) is not int or not 0<=seed<=0xffffffff:
        raise ValueError("Require >=2 robustness resamples and unsigned 32-bit seed")
    keys=sorted(strata)
    sizes=[len(strata[g]) for g in keys]
    p=[n/sum(sizes) for n in sizes]
    c=result["constraints"]
    low=[w if g in c["locked"] else w*(c["min_ratio"] or 0) for g,w in zip(keys,p)]
    high=[w if g in c["locked"] else min(1,w*c["max_ratio"]) if c["max_ratio"] else 1
          for g,w in zip(keys,p)]
    rng=_mulberry32(seed)
    raw=[[tuple(map(int,row)) for row in strata[g]] for g in keys]
    def aggregate(rows, resample):
        n=len(rows)
        freq=Counter(rows[int(next(rng)*n)] for _ in range(n)) if resample else Counter(rows)
        totals=[0]*len(rows[0])
        for row,k in freq.items():
            for i,bit in enumerate(row):
                totals[i]+=k*bit
        return totals
    def compute(resample):
        return _indicators([aggregate(rows,resample) for rows in raw],sizes,p,low,high)
    point=compute(False)
    samples={k:[] for k in point}
    for _ in range(draws):
        for k,value in compute(True).items():
            if value is not None:
                samples[k].append(value)
    metrics={}
    for k,values in samples.items():
        values.sort()
        ci=[_quantile(values,q) for q in (.025,.975)] if len(values)>=2 and point[k] is not None else None
        metrics[k]=dict(estimate=point[k],ci95=ci,valid=len(values),undefined=draws-len(values))
    return dict(method="stratified-paired-percentile-v1",draws=draws,seed=seed,metrics=metrics,
                constraints=c,singletons=[g for g in keys if len(strata[g])==1])


def _optimize(coeff, costs, floor, budget):
    remaining=budget-floor*sum(costs)
    if remaining<0:
        raise ValueError("Budget cannot cover minimum samples in every group")
    if len(set(costs))==1:
        # Discrete marginal gains decrease monotonically for a/n.
        plan=[floor]*len(coeff)
        heap=[(-a/(floor*(floor+1)),i) for i,a in enumerate(coeff)]
        heapq.heapify(heap)
        for _ in range(remaining//costs[0]):
            _,i=heapq.heappop(heap)
            plan[i]+=1
            n=plan[i]
            heapq.heappush(heap,(-coeff[i]/(n*(n+1)),i))
        return plan
    # Exact integer dynamic programming. Do not silently switch to a heuristic.
    if sum((remaining+1)*(remaining//c+1) for c in costs)>50000000:
        raise ValueError("Unequal-cost search too large. Express costs in coarser integral units.")
    states={0:(0.,[])}
    for a,c in zip(coeff,costs):
        nxt={}
        for used,(value,plan) in states.items():
            for extra in range((remaining-used)//c+1):
                u=used+extra*c
                val=value+a/(floor+extra)
                if u not in nxt or val<nxt[u][0]:
                    nxt[u]=(val,plan+[floor+extra])
        states=nxt
    return states[min(states,key=lambda k:(states[k][0],-k))][1]


def allocate(result, budget, minimum=2, costs=None):
    """Minimize pilot-estimated mean variance across paired model score gaps."""
    strata=_paired(result)
    keys=sorted(strata)
    costs={} if costs is None else costs
    if type(budget) is not int or type(minimum) is not int or min(budget,minimum)<1:
        raise ValueError("Budget and minimum must be positive integers")
    if not isinstance(costs,dict) or set(costs)-set(keys) or any(type(x) is not int or x<1 for x in costs.values()):
        raise ValueError("Costs must map known groups to positive integers")
    unit=[costs.get(g,1) for g in keys]
    sizes=[len(strata[g]) for g in keys]
    weights=[n/sum(sizes) for n in sizes]
    pairs=list(combinations(range(len(result["models"])),2))
    ss=[]
    for g,n in zip(keys,sizes):
        freq=Counter(strata[g])
        value=0.
        for i,j in pairs:
            diffs=[(int(row[i])-int(row[j]),num) for row,num in freq.items()]
            value+=(n*sum(d*d*k for d,k in diffs)-sum(d*k for d,k in diffs)**2)/n
        ss.append(value/len(pairs))
    df=sum(sizes)-len(sizes)
    if df==0:
        raise ValueError("All groups are singletons. Within-group variance is unidentifiable.")
    pooled=sum(ss)/df
    if pooled==0:
        raise ValueError("No within-group variation in paired gaps. Allocation is uninformative.")
    variance=[(s+2*pooled)/(n+1) for s,n in zip(ss,sizes)]
    coeff=[w*w*v for w,v in zip(weights,variance)]
    plan=_optimize(coeff,unit,minimum,budget)
    # Match original proportions subject to the same minimum and budget.
    lo,hi=0.,float(budget)
    for _ in range(60):
        mid=(lo+hi)/2
        if sum(c*max(minimum,w*mid) for c,w in zip(unit,weights))<=budget:
            lo=mid
        else:
            hi=mid
    quota=[max(minimum,w*lo) for w in weights]
    ref=list(map(int,quota))
    def spent(ns):
        return sum(c*n for c,n in zip(unit,ns))
    for i in sorted(range(len(keys)),key=lambda j:ref[j]-quota[j]):
        if spent(ref)+unit[i]<=budget:
            ref[i]+=1
    # Spend whole remaining units even when one expensive item was skipped.
    while spent(ref)+min(unit)<=budget:
        available=budget-spent(ref)
        i=min((j for j,c in enumerate(unit) if c<=available),key=lambda j:ref[j]/quota[j])
        ref[i]+=1
    def loss(ns):
        return sum(a/n for a,n in zip(coeff,ns))
    rows=[dict(group=g,pilot=sizes[i],weight=weights[i],cost=unit[i],variance=variance[i],
               baseline=ref[i],recommended=plan[i]) for i,g in enumerate(keys)]
    return dict(budget=budget,minimum=minimum,spent=spent(plan),baseline_spent=spent(ref),
                baseline_variance=loss(ref),planned_variance=loss(plan),
                estimated_reduction=1-loss(plan)/loss(ref),prior_df=2,groups=rows)


def certificate(r, source, version, grouping=None):
    """Capture the exact TV decision at 5% and the assumptions behind it."""
    from fractions import Fraction
    costs=[m[3] for m in r["margins"] if m[4]=="reversible"]
    n=sum(m[4]!="already_tied" for m in r["margins"])
    k=sum(c<Fraction(1,20) for c in costs)
    sim=r.get("simulation")
    cert=dict(version=version,dataset=Path(source).name,
              input_sha256=hashlib.sha256(Path(source).read_bytes()).hexdigest(),
              grouping=grouping,unit=r["unit"],sizes=r["sizes"],models=r["models"],
              constraints=r["constraints"],budget=.05,eligible_pairs=n,reversible_pairs=k,
              v5=k/n if n else None,min_tv=float(min(costs)) if costs else None,
              min_tv_exact=str(min(costs)) if costs else None,
              scope="Observed group scores fixed. Strict pair reversals at TV <= 5%. Original ties excluded.",
              status=("no eligible pairs" if not n else "reversal feasible" if k else "no strict reversal within budget"))
    if sim:
        cert["simulation"]={key:sim[key] for key in ("budget","seed","law","draws","any_flip")}
        if "joint" in sim:
            cert["simulation"]["joint_any_flip"]=sim["joint"]["any_flip"]
    if "edits" in r:
        cert["min_deletions"]=min((x["delete_reverse"] for x in r["edits"] if x["delete_reverse"]),default=None)
    return cert


def certificate_files(c):
    def pct(v):
        return "N/A" if v is None else f"{v:.4%}"
    label=" ".join(c["dataset"].split())
    def short(text):
        return html.escape(text if len(text)<=40 else text[:37]+"...")
    ratio=pct(c["v5"])
    counts=f'{c["reversible_pairs"]} / {c["eligible_pairs"]}'
    title=f'MixAudit {c["version"]}'
    constraints=c["constraints"]
    bounds=f'Ratios {constraints["min_ratio"] or 0} to {constraints["max_ratio"] or "unbounded"} · {len(constraints["locked"])} locked'
    if not constraints["locked"] and constraints["min_ratio"] is None and constraints["max_ratio"] is None:
        bounds="No additional weight bounds"
    metrics=[("Minimum TV",pct(c["min_tv"])),("V(5%)",ratio),("Pairs",counts)]
    card=f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 322" width="800" height="322">
<title>Ranking stability · {short(label)}</title>
<rect width="800" height="322" rx="18" fill="#102b3d"/>
<g font-family="Arial,sans-serif" fill="#ebf7fb">
<text x="30" y="39" font-size="17" fill="#7de1d1">{title}  /  RANKING STABILITY</text>
<text x="30" y="80" font-size="24" font-weight="bold">{short(label)}</text>
<text x="30" y="110" font-size="16">{len(c['models'])} systems · {len(c['sizes'])} groups · {sum(c['sizes'].values())} {c['unit']} · {html.escape(bounds)}</text>
<path d="M30 130H770" stroke="#446075"/>"""
    for i,(name,value) in enumerate(metrics):
        x=30+250*i
        card+=f'<text x="{x}" y="165" font-size="16">{name}</text><text x="{x}" y="207" font-size="32" fill="#7de1d1">{value}</text>'
    card+=f"""<text x="30" y="248" font-size="16">{c['status'].capitalize()} · Fixed scores, originally non-tied pairs only</text>
<text x="30" y="276" font-size="14">Minimum tie TV among reversible pairs · Each pair may use a different shift</text>
<text x="30" y="302" font-size="13" fill="#aac5d5">Input SHA-256 {c['input_sha256'][:16]} · See certificate.json for full scope</text></g></svg>"""
    badge=f"""<svg xmlns="http://www.w3.org/2000/svg" width="196" height="24" role="img">
<title>MixAudit V(5%) {ratio}</title><rect width="196" height="24" rx="4" fill="#102b3d"/>
<path fill="#00736b" d="M113 0h83v24h-83z"/><g font-family="Arial,sans-serif" fill="white" font-size="13" text-anchor="middle">
<text x="57" y="17">MixAudit V(5%)</text><text x="154" y="17">{ratio}</text></g></svg>"""
    raw=json.dumps(c,indent=2,ensure_ascii=False)
    md="# Ranking stability\n\n![Ranking stability](certificate.svg)\n\n| Metric | Value |\n|---|---|\n"
    md+="".join(f"| {key} | {value} |\n" for key,value in metrics)
    md+="\n"+c["scope"]+" All minima refer to reversible pairs. [Full settings](certificate.json)\n"
    page=f'''<!doctype html><meta charset="utf-8"><title>{title}</title>
<style>body{{font:16px system-ui;margin:4% auto;max-width:800px}}svg{{width:100%;height:auto}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef5f7;padding:16px}}</style>
{card}<p>{html.escape(c["scope"])}</p><pre>{html.escape(raw)}</pre>'''
    return {"certificate.json":raw,"certificate.md":md,"certificate.html":page,
            "certificate.svg":card,"badge.svg":badge}


def managed_design(root):
    marker=root/".mixaudit"
    return (not root.is_symlink() and marker.is_file() and not marker.is_symlink()
            and marker.read_bytes()==b"MixAudit design outputs\n")


def write_design(r, destination):
    root=Path(destination)/"design"
    keys=("robustness_ci","allocation","certificate")
    if managed_design(root):
        i=1
        while root.with_name(f"design.previous.{i}").exists():
            i+=1
        root.rename(root.with_name(f"design.previous.{i}"))
    if not any(k in r for k in keys):
        return
    root.mkdir()
    (root/".mixaudit").write_text("MixAudit design outputs\n",encoding="utf-8")
    if "certificate" in r:
        for name,content in certificate_files(r["certificate"]).items():
            (root/name).write_text(content,encoding="utf-8")
    for name in ("robustness_ci","allocation"):
        if name not in r:
            continue
        data=r[name]
        (root/(name+".json")).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8")
        if name=="allocation":
            rows=data["groups"]
        else:
            rows=[dict(metric=k,estimate=v["estimate"],lower=(v["ci95"] or [None,None])[0],
                       upper=(v["ci95"] or [None,None])[1],valid=v["valid"],undefined=v["undefined"])
                  for k,v in data["metrics"].items()]
        with (root/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
