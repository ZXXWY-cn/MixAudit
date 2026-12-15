import contextlib
import csv
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from fractions import Fraction as F
from mixaudit import audit, export, main, margin, stability_curve


class Tests(unittest.TestCase):
    def parse(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"scores.csv"
            path.write_text("group,tasks,A,B\n"+rows, encoding="utf-8-sig")
            return audit(path)

    def test_real_data(self):
        r = audit(Path(__file__).parent/"examples"/"swebench.csv")
        self.assertEqual(sum(r['sizes'].values()), 500)
        self.assertEqual(len(r['scenarios'][1]['flips']), 6)
        django = next(s for s in r['scenarios'] if s['name']=='omit:django__django')
        self.assertEqual(len(django['flips']), 4)
        self.assertIn(('django__django', F(231,500), F(1155,2769),
                       'claude-4-6-opus', 'gemini-3-flash-high'),r['thresholds'])
        for a,b,gap,cost,status,moves in r['margins']:
            if cost is None:
                continue
            self.assertEqual(sum(x[2] for x in moves),cost)
            w={g:F(n,500) for g,n in r['sizes'].items()}
            for src,dst,v in moves:
                w[src]-=v
                w[dst]+=v
            self.assertGreaterEqual(min(w.values()),0)
            self.assertEqual(sum(w.values()),1)
            self.assertEqual(sum(w[g]*(s[a]-s[b]) for g,s in r['local'].items()),0)

    def test_ties(self):
        self.assertEqual(self.parse('x,1,1,0\ny,1,0,1')['margins'][0][4],'already_tied')
        self.assertEqual(self.parse('x,1,1,0\ny,1,1,0')['margins'][0][4],'dominant')
        self.assertEqual(self.parse('x,1,1,0\ny,1,0,0')['margins'][0][4],'tie_only')
        r=self.parse('x,3,3,0\ny,1,0,1')
        self.assertEqual(r['scenarios'][1]['flips'],[])
        self.assertEqual(r['margins'][0][3],F(1,4))

    def test_multiple_donors(self):
        amount,moves=margin({'x':F(1),'y':F(1,2),'z':F(-1,2)},
                            {'x':F(1,10),'y':F(8,10),'z':F(1,10)})
        self.assertEqual(amount,F(2,5))
        self.assertEqual(len(moves),2)

    def test_invalid(self):
        for row in ('a,1,0,1','a,0,0,0','a,1,2,1','a,1,1,','a,1,1,-1','a,1,1','a,1,0.5,1'):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.parse('a,2,1,1\n'+row if row=='a,1,0,1' else 'b,2,1,1\n'+row)
        with self.assertRaises(ValueError):
            self.parse('g,2,2,2')

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            export(self.parse('</script>,1,1,0\n第二组,3,0,3'),tmp)
            self.assertEqual(len(list(Path(tmp).glob('*.csv'))),3)
            self.assertEqual((Path(tmp)/'index.html').read_text(encoding='utf8').count('</script>'),1)

    def test_readme_example_csv_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            csv_path = tmp_dir / "alpha_beta.csv"
            csv_path.write_text("group,tasks,Alpha,Beta\ncode,80,72,64\nmath,20,10,14\n", encoding="utf-8")
            out_dir = tmp_dir / "report"
            result = audit(csv_path)
            export(result, out_dir)

            with (out_dir / "scores.csv").open(encoding="utf-8-sig", newline="") as f:
                scores = {row[0]: row[1:] for row in csv.reader(f)}
            self.assertEqual(scores["task_weighted"], ["0", "82.0", "78.0"])
            self.assertEqual(scores["equal_groups"], ["1", "70.0", "75.0"])

            with (out_dir / "thresholds.csv").open(encoding="utf-8-sig", newline="") as f:
                thr_rows = list(csv.reader(f))[1:]
            self.assertEqual(len(thr_rows), 2)
            math_thr = next(r for r in thr_rows if r[0] == "math")
            self.assertAlmostEqual(float(math_thr[2]), 33.333333, places=5)

            with (out_dir / "margins.csv").open(encoding="utf-8-sig", newline="") as f:
                margin_rows = list(csv.reader(f))[1:]
            self.assertEqual(len(margin_rows), 1)
            self.assertEqual(margin_rows[0][:2], ["Alpha", "Beta"])
            self.assertAlmostEqual(float(margin_rows[0][3]), 13.333333, places=5)
            self.assertEqual(margin_rows[0][4], "reversible")

    def test_cli_and_lang(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            csv_path = tmp_dir / "input.csv"
            csv_path.write_text("group,tasks,M1,M2\ng1,3,3,0\ng2,1,0,1\n", encoding="utf-8")
            out_dir = tmp_dir / "out"

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                main([str(csv_path), "-o", str(out_dir), "--lang", "en"])

            stdout = buf.getvalue()
            self.assertIn("4 tasks | 2 groups | 2 models", stdout)
            self.assertIn("Equal-weight reversals: 0", stdout)
            self.assertIn("Most fragile pair: M1 vs M2 (25.0000% min TV)", stdout)
            self.assertIn("Stability V(5%): 0.0% (0/1 pairs)", stdout)

            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertEqual(html.count("</script>"), 1)
            m = re.search(r"const data = JSON\.parse\((\".*?\")\);", html)
            self.assertIsNotNone(m)
            payload = json.loads(json.loads(m.group(1)))
            self.assertEqual(payload["lang"], "en")

            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([str(csv_path), "-o", str(out_dir), "--lang", "fr"])
            with self.assertRaises(ValueError):
                export(audit(csv_path), out_dir, lang="fr")

            clobber_csv = out_dir / "scores.csv"
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([str(clobber_csv), "-o", str(out_dir)])

    def test_edge_cases_and_escaping(self):
        r = self.parse(" , , , \n\ng1,2,2,0\n   \ng2,2,0,2\n")
        self.assertEqual(sum(r["sizes"].values()), 4)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for bad in (
                "group,tasks,A,A\ng1,2,1,1\ng2,2,1,1\n",
                "group,count,A,B\ng1,2,1,1\ng2,2,1,1\n",
                "group,tasks,A\ng1,2,1\ng2,2,1\n",
            ):
                p = tmp_dir / "bad.csv"
                p.write_text(bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    audit(p)

            special = tmp_dir / "special.csv"
            special.write_text(
                'group,tasks,"<script>A&""1""",B\n"</script>",2,2,0\n"g&2",2,0,2\n',
                encoding="utf-8",
            )
            out = tmp_dir / "out"
            export(audit(special), out)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertEqual(html.count("</script>"), 1)

    def test_stability_curve(self):
        # Synthetic: A vs B already_tied, A vs C reversible at 1/4, B vs C tie_only at 1/2
        # Wait: craft 4 models across 2 groups (3, 1) to test strict < eps, already_tied, tie_only, dominant
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "stab.csv"
            p.write_text(
                "group,tasks,A,B,C,D\n"
                "g1,3,3,0,2,0\n"
                "g2,1,0,3,1,0\n",
                encoding="utf-8",
            )
            # Wait: g2 has tasks=1, so solved <= 1! Let's use valid counts:
            p.write_text(
                "group,tasks,M1,M2,M3,M4\n"
                "g1,3,3,0,3,0\n"
                "g2,1,0,1,0,0\n",
                encoding="utf-8",
            )
            # Total tasks=4: M1=3/4, M3=3/4 (already_tied!), M2=1/4, M4=0
            # Pairs (6): (M1,M3) already_tied; (M1,M2) reversible cost=1/4; (M3,M2) reversible cost=1/4;
            # (M1,M4) dominant; (M3,M4) dominant; (M2,M4) tie_only cost=1/4 (M2=0 in g1,1 in g2; M4=0,0)
            r = audit(p)
            sc = stability_curve(r, (F(1, 4), F(26, 100)))
            self.assertEqual(sc["total_non_tied"], 5)
            # Strict < 1/4 excludes cost == 1/4; 0.26 > 1/4 includes the 2 reversible pairs (excludes tie_only & dominant)
            self.assertEqual(sc["points"][0]["reversible"], 0)
            self.assertEqual(sc["points"][0]["ratio"], F(0))
            self.assertEqual(sc["points"][1]["reversible"], 2)
            self.assertEqual(sc["points"][1]["ratio"], F(2, 5))

        real = audit(Path(__file__).parent / "examples" / "swebench.csv")
        sc_real = stability_curve(real)
        self.assertEqual(sc_real["total_non_tied"], 53)
        ratios = [pt["ratio"] for pt in sc_real["points"]]
        self.assertEqual(ratios, sorted(ratios))

    def test_v02_report_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            export(audit(Path(__file__).parent / "examples" / "swebench.csv"), out)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertEqual(html.count("</script>"), 1)
            self.assertIn("[hidden]{display:none!important}", html)
            for token in (
                'id="heatmapSvg"',
                'id="stabilitySvg"',
                'id="latexOut"',
                'id="printBtn"',
                'id="autoSummaryBox"',
                "function initMultiSliders()",
                "function syncMultiSliders(",
            ):
                self.assertIn(token, html)
            m = re.search(r"function syncMultiSliders\(.*?\n\}", html, re.S)
            self.assertIsNotNone(m)
            self.assertNotIn("replaceChildren", m.group(0))

    def test_v02_bugfixes(self):
        html = (Path(__file__).parent / "report.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("</script>"), 1)
        self.assertIn("const pts = [[X(0), Y(0)]];", html)
        self.assertNotIn("const pts = [[0, 0]];", html)
        for token in ("tieOrigPrefix", "tieCurrAt", "tieCurrBoundary", "tieCurrAlways", "tieCurrNone"):
            self.assertIn(token, html)
        summary_fn = re.search(r"function buildAutoSummary\(\).*?\n\}", html, re.S)
        self.assertIsNotNone(summary_fn)
        body = summary_fn.group(0)
        for status_token in ("tie_only", "dominant", "already_tied"):
            self.assertIn(status_token, body)

    def test_constrained_margin_and_audit(self):
        # Unconstrained vs constrained on synthetic data
        gaps = {"x": F(1), "y": F(1, 2), "z": F(-1, 2)}
        w = {"x": F(1, 10), "y": F(8, 10), "z": F(1, 10)}
        self.assertEqual(margin(gaps, w, bounds=None), margin(gaps, w))

        # Tight cap on receiver z (max 0.25 -> cap 0.15) makes 0.5*1 + 0.8*0.5? Wait: initial gap = 0.1 + 0.4 - 0.05 = 0.45.
        # Moving 0.10 from x to z reduces by 0.15, leaving 0.30; remaining cap on z is 0.05 (reduces by 0.05), leaving 0.25 -> infeasible!
        tight_bounds = {"x": (F(0), F(1)), "y": (F(0), F(1)), "z": (F(0), F(1, 4))}
        self.assertEqual(margin(gaps, w, bounds=tight_bounds), (None, []))

        # Cap z at 0.40 (cap 0.30) and drain x (0.10 -> -0.15) + y (0.20 -> -0.20) + wait: x->z (0.10 * 1.5 = 0.15), y->z (0.20 * 1.0 = 0.20) => 0.35 (still need 0.10)!
        # Let's test exact boundary where x is locked and y supplies to z: cap z at 0.60 (cap 0.50).
        # Initial gap=0.45. With x locked, only y->z (gain=1.0) works: cost = 0.45.
        lock_x = {"x": (F(1, 10), F(1, 10)), "y": (F(0), F(1)), "z": (F(0), F(1))}
        cost_x, moves_x = margin(gaps, w, bounds=lock_x)
        self.assertEqual(cost_x, F(45, 100))
        self.assertEqual(moves_x, [("y", "z", F(45, 100))])

        # Real SWE-bench data with min_ratio=0.5, max_ratio=2.0, locked=("pallets__flask", "mwaskom__seaborn")
        swebench = Path(__file__).parent / "examples" / "swebench.csv"
        uncon = audit(swebench)
        con = audit(swebench, min_ratio=0.5, max_ratio=2.0, locked=("pallets__flask", "mwaskom__seaborn"))
        self.assertEqual(con["constraints"], {
            "min_ratio": 0.5,
            "max_ratio": 2.0,
            "locked": ["mwaskom__seaborn", "pallets__flask"],
        })
        w_real = {g: F(n, 500) for g, n in con["sizes"].items()}
        for a, b, gap, cost, status, moves in con["margins"]:
            if status in ("reversible", "tie_only"):
                q = dict(w_real)
                for src, dst, amt in moves:
                    q[src] -= amt
                    q[dst] += amt
                self.assertEqual(sum(q.values()), 1)
                self.assertEqual(sum(q[g] * (con["local"][g][a] - con["local"][g][b]) for g in q), 0)
                self.assertEqual(q["pallets__flask"], w_real["pallets__flask"])
                self.assertEqual(q["mwaskom__seaborn"], w_real["mwaskom__seaborn"])
                for g, val in q.items():
                    if g not in ("pallets__flask", "mwaskom__seaborn"):
                        self.assertGreaterEqual(val, F(1, 2) * w_real[g])
                        self.assertLessEqual(val, 2 * w_real[g])
        sc_uncon = stability_curve(uncon, (F(5, 100),))
        sc_con = stability_curve(con, (F(5, 100),))
        self.assertLessEqual(sc_con["points"][0]["ratio"], sc_uncon["points"][0]["ratio"])

        for bad_kwargs in (
            {"min_ratio": 1.5},
            {"max_ratio": 0.5},
            {"locked": ("no_such_group",)},
        ):
            with self.assertRaises(ValueError):
                audit(swebench, **bad_kwargs)

    def test_cli_constraints(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            csv_path = tmp_dir / "input.csv"
            csv_path.write_text("group,tasks,M1,M2\ng1,3,3,0\ng2,1,0,1\n", encoding="utf-8")
            out_dir = tmp_dir / "out"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                main([str(csv_path), "-o", str(out_dir), "--min-ratio", "0.5", "--max-ratio", "2.0", "--lock", "g2"])
            stdout = buf.getvalue()
            self.assertIn("Constraints:", stdout)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            m = re.search(r"const data = JSON\.parse\((\".*?\")\);", html)
            payload = json.loads(json.loads(m.group(1)))
            self.assertEqual(payload["constraints"], {"min_ratio": 0.5, "max_ratio": 2.0, "locked": ["g2"]})

    def test_v03_report_features(self):
        html = (Path(__file__).parent / "report.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("</script>"), 1)
        for token in (
            'id="csvFileInput"',
            'id="cMinRatio"',
            'id="cMaxRatio"',
            "function auditFromCsvText(",
            "function computeConstrainedMargin(",
        ):
            self.assertIn(token, html)

    def test_rank_intervals(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "tied.csv"
            # A & B tied at 3/4 (opposite across g1/g2); C strictly dominated in every group
            p.write_text("group,tasks,A,B,C\ng1,2,2,1,0\ng2,2,1,2,0\n", encoding="utf-8")
            r = audit(p)
            env = {x["model"]: x for x in r["rank_intervals"]}
            self.assertEqual(env["A"], {"model": "A", "orig_rank": 1, "best_rank": 1, "worst_rank": 2})
            self.assertEqual(env["B"], {"model": "B", "orig_rank": 1, "best_rank": 1, "worst_rank": 2})
            self.assertEqual(env["C"], {"model": "C", "orig_rank": 3, "best_rank": 3, "worst_rank": 3})

            # Boundary-tie case: C ties A at g2=1 and ties B at g1=1 -> pairwise outer envelope is [1, 3]
            p2 = Path(tmp) / "boundary.csv"
            p2.write_text("group,tasks,A,B,C\ng1,1,1,0,0\ng2,1,0,1,0\n", encoding="utf-8")
            env2 = {x["model"]: x for x in audit(p2)["rank_intervals"]}
            self.assertEqual(env2["C"], {"model": "C", "orig_rank": 3, "best_rank": 1, "worst_rank": 3})

        swebench = Path(__file__).parent / "examples" / "swebench.csv"
        uncon = audit(swebench)
        con = audit(swebench, min_ratio=0.5, max_ratio=2.0)
        uncon_map = {x["model"]: x for x in uncon["rank_intervals"]}
        con_map = {x["model"]: x for x in con["rank_intervals"]}
        for m, cu in uncon_map.items():
            cc = con_map[m]
            self.assertLessEqual(cu["best_rank"], cu["orig_rank"])
            self.assertLessEqual(cu["orig_rank"], cu["worst_rank"])
            self.assertGreaterEqual(cc["best_rank"], cu["best_rank"])
            self.assertLessEqual(cc["worst_rank"], cu["worst_rank"])

    def test_per_instance_and_paired_bootstrap(self):
        ex = Path(__file__).parent / "examples"
        grouped = audit(ex / "swebench.csv")
        inst_a = audit(ex / "swebench_instances.csv", bootstrap=300, seed=42)
        inst_b = audit(ex / "swebench_instances.csv", bootstrap=300, seed=42)

        for key in ("models", "sizes", "local", "scenarios", "thresholds", "margins", "rank_intervals"):
            self.assertEqual(inst_a[key], grouped[key])
        self.assertIsNone(grouped["bootstrap"])
        self.assertEqual(inst_a["bootstrap"], inst_b["bootstrap"])

        boot = inst_a["bootstrap"]
        base_scores = inst_a["scenarios"][0]["scores"]
        for m, info in boot["models"].items():
            lo, hi = info["ci95"]
            self.assertLessEqual(0.0, lo)
            self.assertLessEqual(lo, float(base_scores[m]))
            self.assertLessEqual(float(base_scores[m]), hi)
            self.assertLessEqual(hi, 1.0)
            self.assertGreaterEqual(info["p_rank1"], 0.0)
            self.assertLessEqual(info["p_rank1"], 1.0)

        for a, b, d_lo, d_hi, p_gt, p_lt in boot["pairs"]:
            self.assertLessEqual(d_lo, d_hi)
            self.assertLessEqual(p_gt + p_lt, 1.0 + 1e-12)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            export(grouped, tmp_dir / "grp")
            self.assertEqual(len(list((tmp_dir / "grp").glob("*.csv"))), 3)
            export(inst_a, tmp_dir / "inst")
            self.assertEqual(len(list((tmp_dir / "inst").glob("*.csv"))), 4)
            self.assertTrue((tmp_dir / "inst" / "bootstrap.csv").exists())

            bad1 = tmp_dir / "bad_val.csv"
            bad1.write_text("task_id,group,A,B\nt1,g1,2,0\nt2,g2,0,1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                audit(bad1)

            bad2 = tmp_dir / "dup_id.csv"
            bad2.write_text("task_id,group,A,B\nt1,g1,1,0\nt1,g2,0,1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                audit(bad2)

    def test_mmlu_pro_example(self):
        r = audit(Path(__file__).parent / "examples" / "mmlu_pro.csv")
        self.assertEqual(len(r["sizes"]), 14)
        self.assertGreaterEqual(len(r["models"]), 6)
        self.assertEqual(sum(r["sizes"].values()), 12002)
        self.assertEqual(len(r["rank_intervals"]), len(r["models"]))

    def test_v04_report_features(self):
        html = (Path(__file__).parent / "report.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("</script>"), 1)
        for token in (
            'id="rankIntervalSvg"',
            'id="bootstrapCiSvg"',
            'id="winRateSvg"',
            "function computeRankIntervals(",
            "function runPairedBootstrap(",
        ):
            self.assertIn(token, html)

    def test_bundle_and_v041_polish(self):
        ex = Path(__file__).parent / "examples"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "bundled"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                main([
                    str(ex / "swebench_instances.csv"),
                    "--primary-label", "SWE-bench",
                    "--bundle", f"MMLU-Pro={ex / 'mmlu_pro.csv'}",
                    "-o", str(out_dir),
                    "--lang", "en",
                ])
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertEqual(html.count("</script>"), 1)
            for token in ('id="presetSelect"', 'id="downloadSampleBtn"'):
                self.assertIn(token, html)
            m = re.search(r"const data = JSON\.parse\((\".*?\")\);", html)
            self.assertIsNotNone(m)
            payload = json.loads(json.loads(m.group(1)))
            self.assertEqual(len(payload["presets"]), 2)
            self.assertEqual(payload["presets"][0]["label"], "SWE-bench")
            self.assertEqual(payload["presets"][1]["label"], "MMLU-Pro")
            self.assertEqual(len(payload["presets"][1]["data"]["sizes"]), 14)

            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([str(ex / "swebench.csv"), "--bundle", "bad_spec", "-o", str(out_dir)])


if __name__ == '__main__':
    unittest.main()
