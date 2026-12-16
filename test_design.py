import contextlib
import io
import itertools
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import mixaudit as m
import mixaudit_design as d


class DesignTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src=Path(tmp.name)/"a&b.csv"
        self.out=Path(tmp.name)/"demo"
        self.r=self.sample(["10","10","10","00"],["01","00"])

    def sample(self,x,y):
        rows=[f"private{i},{g},{a},{b}" for g,items in zip("xy",(x,y))
              for i,(a,b) in enumerate(items,start=0 if g=="x" else len(x))]
        self.src.write_text("task_id,group,A,B\n"+"\n".join(rows)+"\n")
        return m.audit(self.src,retain_pairs=True)

    def test_reference_metrics(self):
        for opt in ({},{"max_ratio":1.6},{"min_ratio":0.25},{"locked":["x"]}):
            r=m.audit(self.src,retain_pairs=True,**opt)
            metrics=d.robustness_ci(r,10)["metrics"]
            kl=m.divergences(r)[0]["kl_nats"]
            if kl is None:
                self.assertIsNone(metrics["min_kl_nats"]["estimate"])
            else:
                self.assertAlmostEqual(metrics["min_kl_nats"]["estimate"],kl)
                self.assertAlmostEqual(metrics["min_tv"]["estimate"],float(r["margins"][0][3]))

    def test_bootstrap(self):
        a=d.robustness_ci(self.r,100,0)
        self.assertEqual(a,d.robustness_ci(self.r,100,0))
        for metric in a["metrics"].values():
            self.assertEqual(metric["valid"]+metric["undefined"],100)
            self.assertGreater(metric["undefined"],0)
            self.assertLessEqual(*metric["ci95"])
        with self.assertRaises(ValueError):
            d.robustness_ci(self.r,1)

    def test_boundary(self):
        r=self.sample(["10"]*11,["01"]*9)
        self.assertEqual(d.certificate(r,self.src,"test")["reversible_pairs"],0)
        self.assertEqual(d.robustness_ci(r,10)["metrics"]["v5"]["estimate"],0)
        self.assertIsNone(d.robustness_ci(m.audit(self.src,retain_pairs=True,min_ratio=10/11),5)["metrics"]["min_tv"]["estimate"])

    def test_ties(self):
        r=self.sample(["10"],["01"])
        self.assertIsNone(d.certificate(r,self.src,"test")["v5"])
        a=d.robustness_ci(r,5)
        self.assertEqual(len(a["singletons"]),2)
        for metric in a["metrics"].values():
            self.assertIsNone(metric["ci95"])
        with self.assertRaises(ValueError):
            d.allocate(r,5)

    def test_optimal(self):
        for costs in ([1,1,1],[1,3,2],[4,2,4]):
            for budget in range(20,28):
                plan=d._optimize([1,3,7],costs,2,budget)
                def spent(ns):
                    return sum(c*n for c,n in zip(costs,ns))
                def loss(ns):
                    return sum(c/n for c,n in zip([1,3,7],ns))
                self.assertLessEqual(spent(plan),budget)
                self.assertAlmostEqual(loss(plan),min(loss(ns) for ns in itertools.product(
                    *(range(2,budget//c+1) for c in costs)) if spent(ns)<=budget))

    def test_costs(self):
        a=d.allocate(self.r,31,costs={"x":3})
        self.assertLessEqual(a["spent"],31)
        self.assertLessEqual(a["planned_variance"],a["baseline_variance"])
        for costs in ({"x":0},{"x":True},{"y":1.5},{"missing":1}):
            with self.assertRaises(ValueError):
                d.allocate(self.r,31,costs=costs)
        with self.assertRaises(ValueError):
            d.allocate(self.r,3)
        with self.assertRaises(ValueError):
            d.allocate(self.sample(["10"]*3,["01"]*2),10)

    def test_counts_only(self):
        r=m.audit(m.DATA/"examples/swebench.csv")
        for op in (d.allocate,d.robustness_ci):
            with self.assertRaises(ValueError):
                op(r,100)
        self.assertEqual(d.certificate(r,m.DATA/"examples/swebench.csv","test")["reversible_pairs"],12)

    def test_export(self):
        args=[str(self.src),"-o",str(self.out),"--paper","--certificate"]
        with contextlib.redirect_stdout(io.StringIO()):
            m.main(args+["--robustness-ci","30","--allocate","10"])
            for name in ("allocation","robustness_ci"):
                self.assertTrue((self.out/"paper"/(name+".tex")).is_file())
                json.loads((self.out/"design"/(name+".json")).read_text())
            self.assertNotIn("private0",(self.out/"index.html").read_text())
            for name in ("badge","certificate"):
                ET.parse(self.out/"design"/(name+".svg"))
            m.main(args)
            self.assertTrue((self.out/"design.previous.1/allocation.csv").exists())
            self.assertFalse((self.out/"paper/allocation.tex").exists())
            (self.out/"design/.mixaudit").write_text("mine")
            with self.assertRaises(SystemExit),contextlib.redirect_stderr(io.StringIO()):
                m.main(args)
