import contextlib
import hashlib
import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import mixaudit
import mixaudit_paper


class PaperTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "input.csv"
        self.out = self.root / "result"
        self.paper = self.out / "paper"

    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            mixaudit.main(["audit", str(self.src), "-o", str(self.out), *args])

    def metadata(self):
        return json.loads((self.paper / "reproducibility.json").read_text(encoding="utf-8"))

    def test_paper(self):
        self.src.write_text("task_id,group,A_1,B&2\n1,<g>,1,0\n2,x,1,0\n3,x,0,1\n")
        args = ["--paper","--lock","<g>","--bootstrap","17","--simulate","20","--seed","5"]
        self.run_cli(*args)
        self.assertEqual(set(mixaudit_paper.FILES), {p.name for p in self.paper.iterdir()})
        info = self.metadata()
        self.assertEqual(info["bootstrap"], {"seed":5, "resamples":17})
        self.assertEqual(info["simulation"]["draws"],20)
        self.assertEqual(info["constraints"]["locked"],["<g>"])
        self.assertEqual(info["input_sha256"],hashlib.sha256(self.src.read_bytes()).hexdigest())
        for name,digest in info["sha256"].items():
            self.assertEqual(digest,hashlib.sha256((self.paper/name).read_bytes()).hexdigest())
        for svg in self.paper.glob("*.svg"):
            ET.parse(svg)
        tex = (self.paper/"results.tex").read_text()
        self.assertIn(r"A\_1", tex)
        self.assertIn(r"B\&2", tex)
        self.assertIn(r"95\% CI", tex)
        self.run_cli(*args)
        self.assertEqual(info,self.metadata())

    def test_ties_and_units(self):
        self.src.write_text("group,units,A,B\nx,10,1,2\ny,10,2,1\n")
        self.run_cli("--paper")
        self.assertIn("N/A", (self.paper/"stability_table.tex").read_text())
        self.assertIn("score units",(self.paper/"methodology.md").read_text())
        self.assertIsNone(self.metadata()["bootstrap"])
        self.assertIsNone(self.metadata()["stability"][0]["ratio"])
        self.assertNotIn("95", (self.paper/"results.tex").read_text())

    def test_protect_bundle(self):
        self.src.write_text("group,tasks,A,B\nx,1,1,0\ny,1,0,1\n")
        self.paper.mkdir(parents=True)
        target = self.paper/"results.tex"
        target.write_bytes(self.src.read_bytes())
        with self.assertRaises(SystemExit):
            self.run_cli("--paper","--bundle",f"Extra={target}")
        self.assertEqual(target.read_bytes(),self.src.read_bytes())

    def test_rounding(self):
        self.src.write_text("group,units,A,B\nx,2000,981,980\ny,2000,1000,1000\n")
        self.run_cli("--paper")
        self.assertIn("49.52", (self.paper/"results.tex").read_text())

    def test_opt_in(self):
        self.src.write_text("group,tasks,A,B\nx,1,1,0\ny,1,0,1\n")
        self.run_cli()
        self.assertFalse(self.paper.exists())
