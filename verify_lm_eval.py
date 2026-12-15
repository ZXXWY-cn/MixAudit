"""Replay pinned public W&B harness logs locally. No inference, no upload."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

from import_lm_eval import convert, summary
from mixaudit import audit

REVISION = "82fdd9e7a279a558ae2fbc6ddfe9bae1d50bac7d"
URL = f"https://codeload.github.com/wandb/lm-eval-harness-importer/zip/{REVISION}"
BIG = "bigbench_simple_text_editing_generate_until"
TINY = "tinyGSM8k"
MODELS = ("gpt-4o", "gpt-5")


def replay(archive, root):
    hashes = {}
    with zipfile.ZipFile(archive) as z:
        prefix = f"lm-eval-harness-importer-{REVISION}/sample-eval-output/"
        for info in z.infolist():
            if not info.filename.startswith(prefix):
                continue
            parts = info.filename[len(prefix):].split("/")
            if len(parts) != 2 or parts[0] not in MODELS or not parts[1].endswith((".json",".jsonl")):
                continue
            path = root / parts[0] / parts[1]
            path.parent.mkdir(exist_ok=True)
            data = z.read(info)
            hashes["/".join(parts)] = hashlib.sha256(data).hexdigest()
            path.write_bytes(data)
    if len(hashes) != 8:
        raise ValueError("Expected eight pinned log files")
    checks = {}
    for name, expected in (("strict-match", 3), ("flexible-extract", 5)):
        out = root / (name + ".csv")
        convert([f"{m}={root / m}" for m in MODELS], out, metric="exact_match",
                task_filters=[BIG+"=none", TINY+"="+name])
        result = audit(out, bootstrap=50)
        if result["sizes"] != {BIG:47, TINY:100} or result["bootstrap"] is None:
            raise ValueError("Incorrect paired sample counts")
        counts = {t:{m:int(result["local"][t][m]*n) for m in MODELS}
                  for t,n in result["sizes"].items()}
        if counts != {BIG:{"gpt-4o":17,"gpt-5":0}, TINY:{"gpt-4o":expected,"gpt-5":0}}:
            raise ValueError("Unexpected exact-match counts")
        checks[name] = counts
    for model in MODELS:
        sample = next((root / model).glob("samples_"+BIG+"_*.jsonl"))
        stamp = sample.stem[len("samples_"+BIG+"_"):]
        grouped = summary(sample.with_name("results_"+stamp+".json"), {BIG}, "exact_match", "none")
        if grouped[BIG] != (47, None, counts[BIG][model]):
            raise ValueError("BIG-Bench samples and summary disagree")
    return dict(revision=REVISION, files=hashes, unweighted_binary_counts=checks,
                paired_per_filter=147, bigbench_summary_verified=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help=URL)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        report = replay(args.archive, Path(tmp))
        manifest = Path(__file__).with_name("docs") / "lm-eval-verification.json"
        if report != json.loads(manifest.read_text(encoding="utf-8")):
            raise SystemExit("Verification failed: unexpected inputs or results")
        print("Verified 8 files, 147 paired items per filter, 2 filter settings and BIG-Bench counts.")
