"""Deterministic paper artifacts from the primary MixAudit result."""
import hashlib
import json
import platform
import unicodedata
from fractions import Fraction
from html import escape
from pathlib import Path

FILES = ("results.tex", "stability_table.tex", "sensitivity.svg", "influence.svg",
         "methodology.md", "citation.bib", "reproducibility.json")
DOI = "10.5281/zenodo.25242319"


def _tex(label):
    specials = {c: "\\" + c for c in "&%$#_{}"}
    specials.update({"\\": r"\textbackslash{}", "~": r"\textasciitilde{}",
                     "^": r"\textasciicircum{}"})
    return "".join(specials.get(c, c) for c in " ".join(label.split()))


def _table(headers, rows):
    end = r" \\"
    return "\n".join([r"\begin{tabular}{l" + "r"*(len(headers)-1) + "}",
                      r"\toprule", " & ".join(headers) + end, r"\midrule",
                      *(" & ".join(row) + end for row in rows),
                      r"\bottomrule", r"\end{tabular}", ""])


def _pct(value):
    # Round once, including exact halfway cases in rational scores.
    rate = value if isinstance(value, Fraction) else Fraction(str(value))
    whole, fraction = divmod(round(rate*10000), 100)
    return f"{whole}.{fraction:02d}"


def _scores(r):
    base, equal = r["scenarios"][:2]
    headers = ["Model", r"Original (\%)", r"Equal (\%)", "Rank bounds"]
    boot = r["bootstrap"]
    if boot:
        headers.append(r"95\% CI (\%)")
    rows = []
    for rank in r["rank_intervals"]:
        m = rank["model"]
        row = [_tex(m), _pct(base["scores"][m]), _pct(equal["scores"][m]),
               f'{rank["best_rank"]}--{rank["worst_rank"]}']
        if boot:
            row.append("[" + ", ".join(map(_pct, boot["models"][m]["ci95"])) + "]")
        rows.append(row)
    return _table(headers, rows)


def _stability(curve):
    n = curve["total_non_tied"]
    rows = [[_pct(p["epsilon"]), str(p["reversible"]), str(n),
             _pct(p["ratio"]) if n else "N/A"] for p in curve["points"]]
    return _table([r"TV budget (\%)", "Reversible", "Non-tied", r"$V(\epsilon)$ (\%)"], rows)


def _label(value):
    return escape(" ".join("".join(c if unicodedata.category(c) != "Cc" else " "
                                    for c in value).split()))


def _svg(title, note, height, body, width=800):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">
<title>{title}</title><desc>{note}</desc>
<rect width="100%" height="100%" fill="white"/>
<g font-family="Arial, sans-serif" font-size="14" fill="#19344a">
<text x="24" y="32" font-size="21" font-weight="bold">{title}</text>
<text x="24" y="56" fill="#436278">{note}</text>
{body}
</g></svg>
'''


def _curve(r, n):
    body = []
    for tick in range(5):
        y = 320 - tick*60
        body.append(f'<path d="M72 {y}H760" stroke="#d5e2e7"/>'
                    f'<text x="61" y="{y+5}" text-anchor="end">{tick*25}%</text>')
    for tick in range(6):
        x = 72 + tick*137.6
        body.append(f'<text x="{x}" y="344" text-anchor="middle">{tick*4}%</text>')
    body.append('<text x="416" y="371" text-anchor="middle">Total variation budget</text>')
    if n:
        costs = sorted(row[3] for row in r["margins"]
                       if row[4] == "reversible" and 5*row[3] < 1)
        path = "M72 320"
        for i, cost in enumerate(costs, 1):
            path += f" H{72+3440*float(cost):.5f} V{320-240*i/n:.5f}"
        body.append(f'<path d="{path} H760" stroke="#00786f" stroke-width="3" fill="none"/>')
    else:
        body.append('<text x="230" y="190">N/A · All original scores tied</text>')
    return _svg("Share of pairs that can reverse", f"Strict reversals under active bounds · {n} non-tied pairs",
                390, "\n".join(body))


def _influence(r):
    rows = sorted(((s["name"][5:], len(s["flips"])) for s in r["scenarios"][2:]),
                  key=lambda item: (-item[1], item[0]))
    maximum = max(1, rows[0][1])
    left = max(200, 36 + 15*max(len(g) for g, _ in rows))
    body = []
    for i, (group, count) in enumerate(rows):
        y = 90 + 26*i
        width = 470*count/maximum
        body.append(f'<text x="{left-14}" text-anchor="end" y="{y}">{_label(group)}</text>'
                    f'<rect x="{left}" y="{y-12}" width="{width:.2f}" height="14" fill="#00786f"/>'
                    f'<text x="{left+width+9:.2f}" y="{y}">{count}</text>')
    return _svg("Leave-one-group-out influence", "Strict pair reversals after omission · unconstrained reference",
                100+26*len(rows), "\n".join(body), max(800, left+530))


def write(r, curve, source, folder, version):
    folder.mkdir(parents=True, exist_ok=True)
    c, boot, sim = r["constraints"], r["bootstrap"], r.get("simulation")
    digest = hashlib.sha256(Path(source).read_bytes()).hexdigest()
    denom = curve["total_non_tied"]
    summary = dict(version=version, python=platform.python_version(),
                   rounding="percent, two decimals, ties to even",
                   random_generator="Mulberry32" if sim or boot else None,
                   input_file=Path(source).name, input_sha256=digest, unit=r["unit"],
                   sizes=r["sizes"], models=r["models"], constraints=c,
                   non_tied_pairs=denom, stability=curve["points"],
                   bootstrap={k:boot[k] for k in ("seed","resamples")} if boot else None,
                   simulation={k:sim[k] for k in ("method","draws","seed","budget","any_flip")} if sim else None,
                   concept_doi=DOI)
    if not denom:
        summary["stability"] = [dict(point, ratio=None) for point in curve["points"]]
    methods = [
        f'# Ranking sensitivity analysis with MixAudit {version}',
        f'We compared {len(r["models"])} systems across {len(r["sizes"])} groups. '
        f'The baseline used group shares of {sum(r["sizes"].values())} '
        + ('score units.' if r["unit"] == "units" else 'task observations.'),
        'We held group scores fixed and measured the minimum total variation distance to a tie. '
        f'At each budget we counted strict reversals attainable for each of {denom} originally non-tied '
        'pairs separately. Each pair may require a different shift. Rank bounds are outer pairwise envelopes. '
        'The equal-weight and group-omission comparisons are unconstrained references.',
        'Weight constraints relative to the original shares (null means no additional bound)\n\n'
        + '    ' + json.dumps(c, ensure_ascii=False),
    ]
    if "divergences" in r:
        summary["divergences"] = ["KL(q||p) in nats", "Pearson chi-square(q||p)"]
        methods.append("For each pair we separately minimized forward KL in nats and Pearson chi-square "
                       "from perturbed to baseline shares subject to a score tie and the same active bounds. "
                       "See divergences.csv for costs and feasibility.")
    if boot:
        methods.append(f'We used {boot["resamples"]} paired bootstrap resamples of shared observations '
                       f'(seed {boot["seed"]}) for percentile 95% intervals on original scores.')
    if sim:
        law = sim.get("law","uniform")
        summary["simulation"]["law"] = law
        radial = {"uniform":"uniform", "center":"Beta(1,2)", "edge":"Beta(2,1)"}[law]
        methods.append(f'We sampled {sim["draws"]} relative directions centered by original weights '
                       f'and {radial} fractions of each feasible ray (TV cap {_pct(sim["budget"])}%, '
                       f'seed {sim["seed"]}). Wilson intervals describe Monte Carlo error under this law only.')
    if sim and "joint" in sim:
        summary["simulation"].update({k:sim[k] for k in ("resampling","resample_seed","singleton_groups")})
        for name in ("sampling","joint"):
            summary["simulation"][name] = sim[name]["any_flip"]
        methods.append(f'We also drew paired binary outcome vectors with replacement within each '
                       f'group at its observed size (seed {sim["resample_seed"]}). Each iteration shared '
                       'the resampled rates between sampling-only and joint analyses and the perturbed '
                       'weights between reweighting-only and joint analyses. We counted strict reversals '
                       'relative to the observed baseline, excluding original ties. The event is at least '
                       'one reversal, conditional on the empirical groups and specified sampling law.')
        if sim["singleton_groups"]:
            methods.append('Singleton groups cannot capture within-group variation. Their number was '
                           + str(len(sim["singleton_groups"])) + '.')
    methods.append('Use booktabs and input the tabular fragments in a table environment. '
                   'For Unicode labels use a compatible font and engine. Cite the dataset separately. '
                   'The software citation uses the all-versions DOI.')
    files = {"results.tex": _scores(r), "stability_table.tex": _stability(curve),
             "sensitivity.svg": _curve(r, denom), "influence.svg": _influence(r),
             "methodology.md": "\n\n".join(methods)+"\n",
             "citation.bib": f"""@misc{{mixaudit,
  author = {{{{MixAudit contributors}}}},
  title = {{{{MixAudit}}: Sensitivity of benchmark rankings to test composition}},
  note = {{Software version {version}}},
  doi = {{{DOI}}},
  url = {{https://github.com/ZXXWY-cn/MixAudit}}
}}
"""}
    if sim and "joint" in sim:
        rows = []
        for label, series in [("Sampling",sim["sampling"]), ("Reweighting",sim), ("Joint",sim["joint"])]:
            event = series["any_flip"]
            rows.append([label, str(event["count"]), _pct(event["probability"]),
                         "[" + ", ".join(map(_pct,event["ci95"])) + "]"]
                        if event else [label, "N/A", "N/A", "N/A"])
        files["joint.tex"] = _table(["Any reversal", "Hits", r"Rate (\%)", r"95\% Wilson CI (\%)"], rows)
    if "groupings" in r:
        summary["groupings"] = r["groupings"]
        def percent(x):
            return "N/A" if x is None else f"{x:.4f}"
        rows = [[_tex(g["field"]),str(g["groups"]),str(g["smallest"]),str(g["equal_flips"]),
                 percent(g["min_tv_pct"]),percent(g["v5_pct"])] for g in r["groupings"]]
        files["groupings.tex"] = _table(["Field","Groups","Min size","Equal flips",
                                        r"Min TV (\%)",r"$V(5\%)$ (\%)"], rows)
        files["methodology.md"] += ("\nWe compared separate partitions of the same items. "
            "The first field defines the primary analysis. Minimum TV is the tie threshold among "
            "strictly reversible pairs. Equal-weight reversals use unconstrained reference weights.\n")
    if "edits" in r:
        keys = ["delete_tie","delete_reverse","replace_tie","replace_reverse"]
        ordered = sorted(r["edits"], key=lambda e:e["delete_reverse"] or float("inf"))
        rows = [[_tex(e["leader"]),_tex(e["challenger"])] +
                ["--" if e[k] is None else str(e[k]) for k in keys] for e in ordered[:10]]
        files["edits.tex"] = _table(["Leader","Challenger","Del. tie","Del. flip",
                                     "Repl. tie","Repl. flip"], rows)
        files["methodology.md"] += ("\nWe report up to ten originally non-tied pairs ordered by "
            "minimum deletions to reverse, retaining at least one item. Dashes denote impossibility. "
            "Replacement bounds allow arbitrary binary outcomes on new items. Both analyses use "
            "unconstrained item counts.\n")
    if "divergences" in r:
        rev = sorted((x for x in r["divergences"] if x["status"]=="reversible"),
                     key=lambda x:x["tv"])[:10]
        rows = [[_tex(x["model_a"]),_tex(x["model_b"]),*(format(x[k],".6g")
                 for k in ("tv","kl_nats","pearson_chi2"))] for x in rev]
        files["divergences.tex"] = _table(["Leader","Challenger","TV","KL (nats)",r"Pearson $\chi^2$"],rows)
        files["methodology.md"] += "\nThe divergence table shows up to ten strictly reversible pairs by ascending TV (fraction).\n"
    if "robustness_ci" in r:
        ci=r["robustness_ci"]
        summary["robustness_ci"]=ci
        rows=[]
        for name,m in ci["metrics"].items():
            label={"min_tv":"Min TV","min_kl_nats":"Min KL (nats)","v5":r"$V(5\%)$"}[name]
            def fmt(x):
                return "N/A" if x is None else format(x,".6g")
            rows.append([label,fmt(m["estimate"]),*(fmt(x) for x in m["ci95"] or [None,None]),
                         str(m["valid"]),str(m["undefined"])])
        files["robustness_ci.tex"]=_table(["Metric","Estimate","2.5th","97.5th","Valid","Undefined"],rows)
        files["methodology.md"]+=(f'\nWe resampled paired outcomes within groups {ci["draws"]} times '
            f'(seed {ci["seed"]}), recomputing ranks, non-tied pairs and reversibility. '
            'TV and V are fractions. Minima consider strictly reversible pairs only. '
            'We report descriptive percentile intervals conditional on defined draws. '
            f'Singleton groups ({len(ci["singletons"])}) have no within-group resampling variation.\n')
    if "allocation" in r:
        plan=r["allocation"]
        summary["allocation"]=plan
        files["allocation.tex"]=_table(["Group","Pilot","Weight","Cost","Reference","Planned"],
            [[_tex(g["group"]),str(g["pilot"]),format(g["weight"],".5f"),str(g["cost"]),
              str(g["baseline"]),str(g["recommended"])] for g in plan["groups"]])
        files["methodology.md"]+=(f'\nFor a fresh evaluation with budget {plan["budget"]} and minimum '
            f'{plan["minimum"]} items per group, we minimized the estimated average variance of pairwise '
            'score differences with fixed target shares. Within-group variances were shrunk toward the '
            'pooled estimate using two prior degrees of freedom. The projected variance change is model-based.\n')
    for stem in ("robustness_ci","allocation","joint", "edits", "groupings", "divergences"):
        if stem+".tex" in files or not (folder/(stem+".tex")).is_file():
            continue
        prior = folder / "reproducibility.json"
        if prior.is_file():
            try:
                old = json.loads(prior.read_text(encoding="utf-8"))
                expected = old["sha256"][(stem+".tex")]
            except (KeyError, TypeError, ValueError):
                expected = None
            if expected == hashlib.sha256((folder/(stem+".tex")).read_bytes()).hexdigest():
                i = 1
                while (folder/f"{stem}.previous.{i}.tex").exists():
                    i += 1
                (folder/(stem+".tex")).rename(folder/f"{stem}.previous.{i}.tex")
    summary["sha256"] = {name: hashlib.sha256(text.encode()).hexdigest() for name,text in files.items()}
    files["reproducibility.json"] = json.dumps(summary, default=float, indent=2, ensure_ascii=False)+"\n"
    for name, text in files.items():
        (folder/name).write_bytes(text.encode())
