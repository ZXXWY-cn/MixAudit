"""Numerical and cross-runtime regression checks against the shipped browser code."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from build_demo import EXAMPLES, PRESETS
from mixaudit import divergences, _draw_mix, _mulberry32, audit, main, simulate, stability_curve


class RobustnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "test.csv"
        self.src.write_text("group,tasks,A,B\nx,6,6,0\ny,4,0,4\n")

    def test_known_probability(self):
        # x decreases with probability 1/2. Given that direction, its weight
        # crosses 0.5 with probability 1/2 under a uniform 0..0.2 radius.
        result = simulate(audit(self.src), 10000, .2, 93)
        self.assertEqual(result, simulate(audit(self.src), 10000, .2, 93))
        self.assertAlmostEqual(result["any_flip"]["probability"], .25, delta=.015)
        self.assertEqual(result["pairs"][0]["count"], result["any_flip"]["count"])
        self.assertEqual(simulate(audit(self.src), 200, .1)["any_flip"]["count"], 0)

    def test_bounded_draws(self):
        rng = _mulberry32(42)
        w, lo, hi = [.5,.3,.15,.05], [.4,.2,.12,.02], [.6,.4,.3,.08]
        for _ in range(1000):
            mix = _draw_mix(w, lo, hi, [0,2,3], .07, rng)
            self.assertAlmostEqual(sum(mix), 1)
            self.assertEqual(mix[1], w[1])
            self.assertTrue(all(a <= v <= b for a,v,b in zip(lo,mix,hi)))
            self.assertLessEqual(sum(abs(a-b) for a,b in zip(w,mix)), .14+1e-12)

    def test_degenerate(self):
        for kw in (dict(locked=["x"]), dict(min_ratio=1), dict(max_ratio=1)):
            self.assertEqual(simulate(audit(self.src, **kw), 250, .9)["any_flip"]["count"], 0)
        self.src.write_text("group,tasks,A,B\nx,1,1,0\ny,1,0,1\n")
        self.assertIsNone(simulate(audit(self.src))["any_flip"])

    def test_parameters(self):
        for args in ((0,.1,1), (10,-.1,1), (10,1.1,1), (10,.1,-1), (10,float("nan"),1)):
            with self.assertRaises(ValueError):
                simulate(audit(self.src), *args)

    def test_export(self):
        main([str(self.src), "--simulate", "100", "--tv-budget", ".3", "-o", str(self.root)])
        data = json.loads((self.root / "simulation.json").read_text())
        self.assertEqual(data, simulate(audit(self.src), 100, .3))
        main([str(self.src), "-o", str(self.root)])
        self.assertFalse((self.root / "simulation.json").exists())
        self.assertTrue((self.root / "simulation.previous.1.json").exists())

    def compare(self, a, b, key=""):
        if isinstance(a, dict):
            self.assertEqual(a.keys(), b.keys(), key)
            for k in a:
                self.compare(a[k], b[k], key+"/"+k)
        elif isinstance(a, list):
            self.assertEqual(len(a), len(b), key)
            for i,(x,y) in enumerate(zip(a,b)):
                self.compare(x, y, f"{key}/{i}")
        elif isinstance(a, float):
            self.assertAlmostEqual(a, b, delta=1e-10, msg=key)
        else:
            self.assertEqual(a,b,key)

    @unittest.skipUnless(shutil.which("node"), "Node required for browser math parity")
    def test_report_parity(self):
        template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
        code = template.split("<script>")[1].split("// Wire events")[0].replace("/*DATA*/", "'{}'")
        # Execute the actual CSV reader, constrained solver and simulation without DOM setup.
        code += """
// Exercise wraparound beyond the JS safe-integer range of an unmasked accumulator.
const longStream=mulberry32(42);
for(let i=0;i<5000000;i++) longStream();
if(longStream()!==EXPECTED_NEXT) throw Error('Mulberry32 drift');
const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(cases.map(c=>{
  const r=auditFromCsvText(c.csv);
  models=r.models; sizes=r.sizes; local=r.local; scenarios=r.scenarios;
  groups=Object.keys(sizes); total=Object.values(sizes).reduce((x,y)=>x+y,0);
  origWeights=Object.fromEntries(groups.map(g=>[g,sizes[g]/total]));
  base=scenarios[0].scores;
  minRatio=c.bounds.min_ratio; maxRatio=c.bounds.max_ratio;
  lockedGroups=new Set(c.bounds.locked);
  unconstrainedMargins=r.margins; initialRankIntervals=[];
  recomputeMargins();
  const job=simulationJob(300,.2,123,r.strata); job.step(17); job.step(283);
  return {models,sizes,local,scenarios,bootstrap:r.bootstrap,thresholds:r.thresholds,
    divergences:margins.map(m=>pairDivergences(m[0],m[1],m[4])),
    laws:['center','edge'].map(law=>{const x=simulationJob(80,.15,12,null,law); x.step(80);return x.result();}),
    margins:margins.map(m=>m.slice(0,5)),rankIntervals,
    stability:stabilityMetrics().points,simulation:job.result()};
})));
"""
        expected_next = next(_mulberry32(42 + 5000000*0x6D2B79F5))
        code = code.replace("EXPECTED_NEXT", str(expected_next))
        script = self.root / "parity.js"
        script.write_text(code, encoding="utf-8")
        cases, expected = [], []
        paths = [EXAMPLES / (name+".csv") for name in PRESETS]+[self.src]
        for path in paths:
            r = audit(path, bootstrap=0)
            for opts in ({}, dict(min_ratio=.5,max_ratio=2,locked=[next(iter(r["sizes"]))])):
                r = audit(path, retain_pairs=path.stem=="swebench_instances", **opts)
                cases.append(dict(csv=path.read_text(encoding="utf-8"),bounds=r["constraints"]))
                fields = {k:r[k] for k in ("models","sizes","local","scenarios","thresholds","bootstrap")}
                fields.update(margins=[m[:5] for m in r["margins"]], rankIntervals=r["rank_intervals"],
                              stability=[dict(eps=v["epsilon"],reversible=v["reversible"],ratio=v["ratio"])
                                         for v in stability_curve(r)["points"]],
                              simulation=simulate(r,300,.2,123,joint="strata" in r))
                fields["divergences"] = [[v["kl_nats"],v["pearson_chi2"]] for v in divergences(r)]
                fields["laws"] = [simulate(r,80,.15,12,law=law) for law in ("center","edge")]
                expected.append(fields)
        raw = subprocess.check_output(["node",str(script)],input=json.dumps(cases).encode(),timeout=60)
        actual = json.loads(raw)
        self.assertEqual(len(actual), len(expected))
        for i,(a,b) in enumerate(zip(json.loads(json.dumps(expected, default=float)),actual)):
            with self.subTest(path=paths[i//2].name, bounded=i%2):
                self.compare(a,b)
