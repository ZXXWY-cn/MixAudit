import contextlib
import io
import itertools
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from mixaudit import audit, edit_distances, main


class SensitivityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)/"input.csv"
        self.out = Path(tmp.name)/"report"
        self.src.write_text("task_id,repo,kind,A,B\nprivate,x,a,1,0\nt2,y,b,1,0\nt3,y,a,0,1\n")
        self.demo = Path(__file__).parent/"examples/swebench_groupings.csv"

    def test_brute_force(self):
        # Compare the closed forms to all deletions and all new item outcomes.
        for n in range(1,7):
            for scores in itertools.combinations_with_replacement([-1,0,1],n):
                if sum(scores)<=0:
                    continue
                instances = [(str(i),"g",{"A":int(v>0),"B":int(v<0)}) for i,v in enumerate(scores)]
                row = edit_distances(instances,["A","B"])[0]
                best = dict.fromkeys(("delete_tie","delete_reverse","replace_tie","replace_reverse"))
                for k in range(n+1):
                    for keep in itertools.combinations(scores,n-k):
                        for op, outcomes in (("delete", [()] if keep else []),
                                             ("replace",itertools.product([-1,0,1], repeat=k))):
                            for extra in outcomes:
                                gap = sum(keep)+sum(extra)
                                key = op+("_tie" if gap==0 else "_reverse")
                                if gap<=0 and best[key] is None:
                                    best[key]=k
                self.assertEqual({k:row[k] for k in best},best,scores)

    def test_counts_and_ids(self):
        r = audit(self.src,group_by="kind,repo",edit_ids=True,bootstrap=0)
        item, = r["edits"]
        self.assertEqual(item["leader_only_ids"],["private","t2"])
        self.assertEqual([item[k] for k in ("delete_tie","delete_reverse","replace_tie","replace_reverse")],
                         [1,2,1,1])
        self.assertEqual(r["sizes"],{"a":2,"b":1})
        self.assertEqual(r["alternatives"][0]["sizes"],{"x":1,"y":2})

    def test_demo(self):
        r=audit(self.demo,group_by=["repo","repo_size"],edits=True,bootstrap=0)
        self.assertEqual([x["groups"] for x in r["groupings"]],[12,3])
        self.assertEqual([x["v5_pct"] for x in r["groupings"]],[22.641509,3.773585])
        self.assertEqual(len(r["edits"]),53)
        self.assertEqual(r["scenarios"][0],r["alternatives"][0]["scenarios"][0])

    def test_invalid(self):
        for fields in ["repo,repo","missing,kind","kind,","repo"]:
            with self.assertRaises(ValueError):
                audit(self.src,group_by=fields)
        with self.assertRaises(ValueError):
            audit(self.src,group_by="repo,kind",locked=["x"])
        with self.assertRaises(ValueError):
            audit(self.demo.with_name("swebench.csv"),edits=True)
        self.src.write_text("task_id,repo,kind,A,B\na,x,a,1,0\nb,y,,1,0\n")
        with self.assertRaises(ValueError):
            audit(self.src,group_by="repo,kind")

    def test_output(self):
        with contextlib.redirect_stdout(io.StringIO()):
            main([str(self.src),"--edits","--group-by","repo,kind","--paper","-o",str(self.out)])
            for name in ("edits.csv","groupings.csv","paper/edits.tex","paper/groupings.tex","index.html"):
                self.assertNotIn("private",(self.out/name).read_text())
            main(["--paper","-o",str(self.out)])
            for name in ("edits.csv","groupings.csv","paper/edits.tex","paper/groupings.tex"):
                self.assertFalse((self.out/name).exists())

    @unittest.skipUnless(shutil.which("node"), "Node required for browser parity")
    def test_browser(self):
        js=Path(__file__).with_name("report.html").read_text().split("<script>")[1].split("// Wire events")[0]
        js=js.replace("/*DATA*/","'{}'")+"""
const r=auditFromCsvText(require('fs').readFileSync(0,'utf8'),'repo,repo_size');
console.log(JSON.stringify([r.edits,r.groupings]));"""
        script=self.out.with_suffix(".js")
        script.write_text(js)
        edits,summary=json.loads(subprocess.check_output(["node",str(script)],input=self.demo.read_bytes()))
        py=audit(self.demo,group_by="repo,repo_size",edits=True,bootstrap=0)
        self.assertEqual(edits,py["edits"])
        for row,expected in zip(summary,py["groupings"]):
            for field in expected:
                if field.endswith("_pct"):
                    self.assertAlmostEqual(row[field],expected[field],places=6)
                else:
                    self.assertEqual(row[field],expected[field])
