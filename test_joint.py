import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mixaudit import audit, main, simulate


class JointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"paired.csv"
        self.path.write_text("task_id,group,A,B\nprivate1,x,1,0\nb,x,1,0\nc,x,0,1\nd,y,0,0\n")
        self.result = audit(self.path, retain_pairs=True, bootstrap=0)

    def test_binomial_reference(self):
        # With 3 draws from (A,A,B) the probability of a B majority is 7/27.
        data = simulate(self.result, 10000, 0, joint=True)
        self.assertAlmostEqual(data["sampling"]["any_flip"]["probability"], 7/27, delta=.015)
        self.assertEqual(data["sampling"], data["joint"])
        self.assertEqual(data["singleton_groups"], ["y"])
        self.assertEqual(data["any_flip"]["count"], 0)

    def test_common_random_draws(self):
        r = audit(Path(__file__).parent/"examples/swebench_instances.csv",
                  bootstrap=0, retain_pairs=True, min_ratio=.5, max_ratio=2)
        trial = simulate(r, 100, .2, 9, joint=True)
        plain = simulate(r, 100, .2, 9)
        self.assertEqual(trial["pairs"],plain["pairs"])
        self.assertEqual(trial["sampling"],simulate(r, 100, 0, 9, joint=True)["sampling"])
        self.assertEqual(trial, simulate(r, 100, .2, 9, joint=True))
        self.assertGreaterEqual(trial["joint"]["any_flip"]["count"],
                                max(p["count"] for p in trial["joint"]["pairs"]))

    def test_lock_keeps_sampling(self):
        r = audit(self.path, locked=["x","y"], retain_pairs=True)
        data = simulate(r, 100, 1, joint=True)
        self.assertGreater(data["sampling"]["any_flip"]["count"],0)
        self.assertEqual(data["joint"], data["sampling"])

    def test_no_invented_pairs(self):
        with self.assertRaises(ValueError):
            simulate(audit(self.path), joint=True)
        with self.assertRaises(ValueError):
            audit(Path(__file__).parent/"examples/swebench.csv", retain_pairs=True)

    def test_all_tied(self):
        self.path.write_text("task_id,group,A,B\na,x,1,0\nb,y,0,1\n")
        r = simulate(audit(self.path, retain_pairs=True), 10, joint=True)
        self.assertIsNone(r["joint"]["any_flip"])
        self.assertEqual(r["joint"]["pairs"], [])

    def test_paper_and_privacy(self):
        folder = self.path.parent / "report"
        args = [str(self.path), "--paper", "--bootstrap", "0", "-o", str(folder)]
        with contextlib.redirect_stdout(io.StringIO()):
            main(args+["--joint"])
            result = json.loads((folder/"simulation.json").read_text())
            self.assertEqual(result["draws"],1000)
            self.assertNotIn("private1",(folder/"index.html").read_text())
            self.assertIn("Joint",(folder/"paper/joint.tex").read_text())
            main(args)
            self.assertFalse((folder/"paper/joint.tex").exists())
