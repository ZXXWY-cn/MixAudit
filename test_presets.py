import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from build_demo import EXAMPLES, PRESETS
from import_humaneval import convert
from mixaudit import audit, export, main


class PresetTests(unittest.TestCase):
    def test_snapshots(self):
        expected = {
            "swebench_instances": (500, 12), "mmlu_pro": (12002, 14),
            "mmlu": (4000, 4), "bbh": (6511, 27), "mgsm": (2750, 11),
            "mmmu": (900, 6), "evalperf_humaneval": (2900, 3),
            "swebench_multilingual": (300, 41), "livecodebench": (10550, 3),
            "livecodebench_time": (10550, 9),
        }
        self.assertEqual(set(PRESETS), set(expected))
        for name, dimensions in expected.items():
            r = audit(EXAMPLES / (name + ".csv"), bootstrap=0)
            self.assertEqual((sum(r["sizes"].values()), len(r["sizes"])), dimensions)
            scaled = name.startswith("livecodebench") or name in ("mmlu", "evalperf_humaneval")
            self.assertEqual(r["unit"], "units" if scaled else "tasks")
        self.assertEqual(*[audit(EXAMPLES / (s + ".csv"))["scenarios"][0]["scores"]
                           for s in ("livecodebench", "livecodebench_time")])

    def test_bundle_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "scores.csv"
            old = (EXAMPLES / "mgsm.csv").read_bytes()
            src.write_bytes(old)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["--bundle", "MGSM=" + str(src), "-o", tmp])
            self.assertEqual(src.read_bytes(), old)
            self.assertFalse((Path(tmp) / "index.html").exists())

    def test_archive_only_known_export(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            paired = audit(EXAMPLES / "swebench_instances.csv", bootstrap=5)
            grouped = audit(EXAMPLES / "mgsm.csv")
            export(paired, tmp)
            path = Path(tmp) / "bootstrap.csv"
            content = path.read_bytes()
            export(grouped, tmp)
            self.assertFalse(path.exists())
            self.assertEqual(path.with_name("bootstrap.previous.csv").read_bytes(), content)
            path.write_bytes(b"personal")
            export(grouped, tmp)
            self.assertEqual(path.read_bytes(), b"personal")

    def test_humaneval(self):
        with tempfile.TemporaryDirectory() as tmp:
            groups, a, b, out = (Path(tmp) / name for name in ("groups.csv", "a", "b", "out"))
            groups.write_text("task_id,group\nHumanEval/1,text\nHumanEval/0,numbers\n")
            def save(path, status):
                data = {"HumanEval/"+str(i): [{"base_status": "pass", "plus_status": s}]
                        for i, s in enumerate(status)}
                path.write_text(json.dumps({"eval": data}))
            specs = [f"A={a}", f"B={b}"]
            save(a, ["pass", "fail"])
            for invalid in (["pass"], ["pass", None]):
                save(b, invalid)
                with self.assertRaises(ValueError):
                    convert(groups, specs, out)
            save(b, ["timeout", "pass"])
            convert(groups, specs, out)
            self.assertEqual(audit(out, bootstrap=0)["local"]["text"], {"A": 0, "B": 1})
            with self.assertRaises(FileExistsError):
                convert(groups, specs, out)
