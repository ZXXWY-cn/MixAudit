"""Small synthetic harness logs. No model or dataset downloads in CI."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from import_lm_eval import convert, main
from mixaudit import audit


class HarnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "input.csv"
        self.runs, self.files = [], []
        for m in ("A", "B"):
            folder = self.root / m
            folder.mkdir()
            self.runs.append(f"{m}={folder}")
            self.files.append(f"{m}={folder}/results.json")
            for task in ("math_basic", "history"):
                path = folder / f"samples_{task}_2026-01-02T03-04-05.012345.jsonl"
                rows = [dict(doc_id=i, doc={"subject": str(i)}, doc_hash=f"{task}-{i}",
                             filter="none", acc=int(i == (m == "A"))) for i in (0, 1)]
                rows.append(dict(rows[0], filter="strict", exact_match=1.0))
                if m == "B":
                    rows.reverse()
                path.write_text("".join(json.dumps(r)+"\n" for r in rows))
            self.save(m)

    def save(self, model, rate=0.5, count=2):
        data = {"results": {t: {"acc,none": rate} for t in ("math_basic", "history", "all")},
                "n-samples": {t: {"effective": count, "original": 200}
                              for t in ("math_basic", "history")}}
        (self.root / model / "results.json").write_text(json.dumps(data))

    def mutate(self, change):
        path = next((self.root / "B").glob("samples_history*"))
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        change(rows)
        path.write_text("".join(json.dumps(r)+"\n" for r in rows))

    def test_end_to_end(self):
        report = self.root / "report"
        with contextlib.redirect_stdout(io.StringIO()):
            main([*self.runs, "-o", str(self.out), "--report", str(report), "--lang", "zh"])
        with self.out.open() as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[1], ["history:0", "history", "0", "1"])
        self.assertEqual(len(rows), 5)
        self.assertTrue((report / "index.html").is_file())
        self.assertTrue((report / "bootstrap.csv").is_file())
        self.assertNotIn("doc_hash", self.out.read_text())

    def test_summary(self):
        self.assertFalse(convert(self.files, self.out))
        r = audit(self.out)
        self.assertEqual(r["sizes"], {"math_basic": 2, "history": 2})
        self.assertIsNone(r["bootstrap"])

    def test_group_by(self):
        convert(self.runs, self.out, tasks=["math_basic"], field="subject")
        self.assertEqual(audit(self.out, bootstrap=0)["sizes"], {"0": 1, "1": 1})

    def test_metric_filter(self):
        convert(self.runs, self.out, metric="exact_match", filter_name="strict")
        self.assertEqual(audit(self.out, bootstrap=0)["sizes"], {"math_basic": 1, "history": 1})

    def test_bad_logs(self):
        path = next((self.root / "B").glob("samples_history*"))
        original = path.read_bytes()
        for change in (lambda r: r.pop(), lambda r: r.append(r[-1]),
                       lambda r: r[-1].update(doc_hash="changed"),
                       lambda r: r[-1].update(acc=0.3), lambda r: r[-1].pop("acc")):
            self.mutate(change)
            with self.assertRaises(ValueError):
                convert(self.runs, self.out)
            self.assertFalse(self.out.exists())
            path.write_bytes(original)

    def test_truncated_logs(self):
        for m in ("A", "B"):
            self.save(m, count=3)
            (self.root / m / "results.json").rename(
                self.root / m / "results_2026-01-02T03-04-05.012345.json")
        with self.assertRaisesRegex(ValueError, "row count"):
            convert(self.runs, self.out)

    def test_filter_per_task(self):
        convert(self.runs, self.out, task_filters=["history=strict", "math_basic=strict"],
                metric="exact_match")
        self.assertEqual(audit(self.out, bootstrap=0)["sizes"], {"math_basic":1, "history":1})
        with self.assertRaises(ValueError):
            convert(self.runs, self.out, task_filters=["history=none", "history=strict"])

    def test_mixed_runs(self):
        (self.root / "A" / "samples_extra_2026-02-01T00-00-00.jsonl").touch()
        with self.assertRaisesRegex(ValueError, "one run"):
            convert(self.runs, self.out)

    def test_summary_errors(self):
        for rate, count in ((0.33, 2), (0.5, 4), (1.3, 2)):
            self.save("A", rate, count)
            with self.assertRaises(ValueError):
                convert(self.files, self.out)

    def test_invalid_arguments(self):
        for specs in (self.runs[:1], [self.runs[0], self.files[1]], [self.runs[0]] * 2):
            with self.assertRaises(ValueError):
                convert(specs, self.out)
        self.out.write_text("keep")
        with self.assertRaises(FileExistsError):
            convert(self.runs, self.out)
        self.assertEqual(self.out.read_text(), "keep")
