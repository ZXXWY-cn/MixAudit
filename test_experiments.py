import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

from mixaudit import audit, divergences, main, simulate


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/"sample.csv"
        self.out=self.root/"out"
        self.write("x,6,6,0\ny,4,0,4\n")

    def write(self,rows):
        self.src.write_text("group,tasks,A,B\n"+rows)

    def test_exact_two_group_solution(self):
        result,=divergences(audit(self.src))
        self.assertAlmostEqual(result["kl_nats"],.5*math.log(.25/.24),places=12)
        self.assertAlmostEqual(result["pearson_chi2"],1/24,places=12)
        self.assertEqual(result["status"],"reversible")

    def test_locked_and_infeasible(self):
        item,=divergences(audit(self.src,locked=["x"]))
        self.assertEqual(item["status"],"infeasible")
        self.assertIsNone(item["kl_nats"])
        self.write("x,6,6,0\ny,4,0,4\nz,10,0,0\n")
        item,=divergences(audit(self.src,locked=["z"]))
        self.assertAlmostEqual(item["pearson_chi2"],1/48)
        self.assertAlmostEqual(item["kl_nats"],.25*math.log(.25/.24))

    def test_boundary(self):
        self.write("x,5,5,0\ny,3,0,0\nz,2,1,1\n")
        item,=divergences(audit(self.src))
        self.assertEqual(item["status"],"tie_only")
        self.assertAlmostEqual(item["kl_nats"],math.log(2))
        self.assertAlmostEqual(item["pearson_chi2"],1)
        self.write("x,1,1,0\ny,1,0,1\n")
        tied,=divergences(audit(self.src))
        self.assertEqual(tied["kl_nats"],0)
        self.assertEqual(tied["pearson_chi2"],0)

    def test_radial_cdfs(self):
        r=audit(self.src)
        for law,expected in [("center",.125),("uniform",.25),("edge",.375)]:
            s=simulate(r,8000,.2,93,law=law)
            self.assertAlmostEqual(s["any_flip"]["probability"],expected,delta=.02)
        with self.assertRaises(ValueError):
            simulate(r,law="other")

    def test_batch(self):
        other=self.root/"other.csv"
        other.write_text("group,tasks,A,B\nx,1,1,0\ny,1,0,1\n")
        args=["batch",str(self.src),str(other),"--simulate","10","-o",str(self.out)]
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            main(args)
            meta=json.loads((self.out/"summary.json").read_text())
            self.assertEqual(len(meta["results"]),2)
            self.assertIsNone(meta["results"][1]["p_center"])
            self.assertTrue((self.out/"run-01"/"laws.json").exists())
            with self.assertRaises(SystemExit):
                main(args)

    def test_failed_batch_not_published(self):
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                main(["batch",str(self.src),str(self.root/"bad.csv"),"-o",str(self.out)])
        self.assertFalse(self.out.exists())

    def test_export(self):
        with contextlib.redirect_stdout(io.StringIO()):
            main([str(self.src),"--law","edge","--divergences","--paper","-o",str(self.out)])
        self.assertTrue((self.out/"divergences.csv").exists())
        self.assertTrue((self.out/"paper"/"divergences.tex").exists())
        self.assertEqual(json.loads((self.out/"simulation.json").read_text())["law"],"edge")
