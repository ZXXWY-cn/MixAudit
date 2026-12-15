"""Import EleutherAI lm-evaluation-harness results into MixAudit (Python 3.9+)."""
import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path

# EvaluationTracker appends the same ISO timestamp to each task in a run.
STAMP = re.compile(r"_(\d{4}-\d\d-\d\dT\d\d[:-]\d\d[:-]\d\d(?:\.\d+)?)$")


def sample_files(folder, tasks):
    files = {}
    stamps = set()
    for path in sorted(folder.rglob("samples_*.jsonl")):
        stem = path.stem[len("samples_"):]
        match = STAMP.search(stem)
        name = STAMP.sub("", stem)
        if tasks and name not in tasks:
            continue
        stamps.add((path.parent, match[1] if match else ""))
        if not name or name in files or len(stamps) > 1:
            raise ValueError(f"{folder}: provide exactly one run per model")
        files[name] = path
    if not files or tasks - files.keys():
        raise ValueError(f"{folder}: missing samples_*.jsonl for requested tasks. "
                         "Use --log_samples or supply results JSON files.")
    return files


def samples(folder, tasks, metric, filter_name, field):
    records = {}
    files = sample_files(folder, tasks)
    first = next(iter(files.values()))
    stamp = STAMP.search(first.stem)
    expected = {}
    if stamp:
        companion = first.with_name(f"results_{stamp[1]}.json")
        if companion.is_file():
            obj = json.loads(companion.read_text(encoding="utf-8-sig"))
            if not isinstance(obj, dict) or not isinstance(obj.get("n-samples", {}), dict):
                raise ValueError(f"{companion}: invalid sample counts")
            expected = obj.get("n-samples", {})
            if not tasks and expected and set(expected) != files.keys():
                raise ValueError(f"{folder}: logs do not match results tasks. Select --task explicitly.")
    for task, path in files.items():
        before = len(records)
        with path.open(encoding="utf-8-sig") as f:
            for line_number, line in enumerate(f, 1):
                if not line.strip():
                    continue
                where = f"{path}:{line_number}"
                try:
                    row = json.loads(line)
                except ValueError as exc:
                    raise ValueError(f"{where}: malformed JSON") from exc
                if not isinstance(row, dict):
                    raise ValueError(f"{where}: expected a sample object")
                if row.get("filter", "none") != filter_name:
                    continue
                doc_id = row.get("doc_id")
                if type(doc_id) is not int or doc_id < 0:
                    raise ValueError(f"{where}: expected nonnegative integer doc_id")
                key = f"{task}:{doc_id}"
                if key in records:
                    raise ValueError(f"{where}: duplicate sample {key}")
                score = row.get(metric)
                if score not in (0, 1):
                    raise ValueError(f"{where}: missing or nonbinary {metric}")
                doc = row.get("doc")
                group = task
                if field:
                    value = doc.get(field) if isinstance(doc, dict) else None
                    if type(value) not in (str, int) or not str(value).strip():
                        raise ValueError(f"{where}: missing category doc.{field}")
                    group = str(value).strip()
                identity = row.get("doc_hash")
                if not identity and doc is not None:
                    identity = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
                if not isinstance(identity, str) or not identity.strip():
                    raise ValueError(f"{where}: need doc_hash or doc for paired analysis")
                records[key] = (group, (identity, row.get("target_hash")), int(score))
        if len(records) == before:
            raise ValueError(f"{path}: no samples for filter {filter_name!r}")
        counts = expected.get(task)
        if expected and (not isinstance(counts, dict) or counts.get("effective") != len(records) - before):
            raise ValueError(f"{path}: row count differs from n-samples.effective")
    return records


def summary(path, tasks, metric, filter_name):
    if metric not in ("acc", "acc_norm", "exact_match"):
        raise ValueError("Summary mode supports acc, acc_norm or exact_match")
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict) or not all(isinstance(obj.get(k), dict)
                                            for k in ("results", "n-samples")):
        raise ValueError(f"{path}: expected results and n-samples objects")
    records = {}
    # n-samples identifies leaf tasks. Group aggregates would double-count them.
    key = f"{metric},{filter_name}"
    for task in sorted(tasks or obj["n-samples"].keys()):
        counts = obj["n-samples"].get(task)
        n = counts.get("effective") if isinstance(counts, dict) else None
        result = obj["results"].get(task)
        rate = result.get(key) if isinstance(result, dict) else None
        if type(n) is not int or n <= 0:
            raise ValueError(f"{path}: invalid effective sample count for {task}")
        if type(rate) not in (int, float) or not 0 <= rate <= 1:
            raise ValueError(f"{path}: missing or invalid {key} for {task}")
        count = rate * n
        if not math.isclose(count, round(count), rel_tol=0, abs_tol=1e-7):
            raise ValueError(f"{path}: {task} cannot recover integer counts. Use sample logs.")
        records[task] = (n, None, round(count))
    return records


def convert(specs, destination, metric="acc", filter_name="none", tasks=(), field=None, task_filters=()):
    models = {}
    for spec in specs:
        name, sep, source = spec.partition("=")
        name = name.strip()
        if (not sep or not name or not source.strip() or name in models
                or name in {"group", "tasks", "task_id"}):
            raise ValueError("Expected unique MODEL=PATH arguments")
        models[name] = Path(source)
    if len(models) < 2:
        raise ValueError("Provide at least two models")
    paired = all(p.is_dir() for p in models.values())
    if not paired and not all(p.is_file() for p in models.values()):
        raise ValueError("Use existing paths, either all run directories or all results JSON files")
    if field and not paired:
        raise ValueError("--group-by requires sample logs")
    tasks = set(tasks)
    filters = {}
    for spec in task_filters:
        task, sep, value = spec.partition("=")
        if not sep or not task or not value or task in filters:
            raise ValueError("Expected unique TASK=FILTER arguments")
        filters[task] = value
    if filters and (tasks or not paired or filter_name != "none"):
        raise ValueError("--task-filter requires logs and replaces --task and --filter")
    reference = None
    columns = []
    for name, path in models.items():
        if filters:
            # Each explicitly selected task may come from its own run.
            data = {}
            for task, value in filters.items():
                data.update(samples(path, {task}, metric, value, field))
        elif paired:
            data = samples(path, tasks, metric, filter_name, field)
        else:
            data = summary(path, tasks, metric, filter_name)
        if reference is None:
            reference = data
        if data.keys() != reference.keys():
            diff = min(data.keys() ^ reference.keys())
            raise ValueError(f"{name}: different sample/task sets at {diff}")
        for key, record in data.items():
            if record[:2] != reference[key][:2]:
                raise ValueError(f"{name}: inconsistent document, group or sample count at {key}")
        columns.append({k: v[2] for k, v in data.items()})
    groups = {r[0] for r in reference.values()} if paired else set(reference)
    if len(groups) < 2:
        raise ValueError("Need at least two tasks or two categories via --group-by")
    header = ["task_id", "group"] if paired else ["group", "tasks"]
    with Path(destination).open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([*header, *models])
        for key in sorted(reference):
            writer.writerow([key, reference[key][0], *(c[key] for c in columns)])
    return paired


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+", metavar="MODEL=PATH",
                        help="one run directory per model, or one results JSON file per model")
    parser.add_argument("-o", "--out", required=True, type=Path, help="new CSV file")
    parser.add_argument("--metric", default="acc", help="binary metric name (default acc)")
    parser.add_argument("--filter", default="none", help="exact filter name (default none)")
    parser.add_argument("--task-filter", action="append", default=[], metavar="TASK=FILTER",
                        help="select one log task and its filter (repeatable, one run per task)")
    parser.add_argument("--task", action="append", default=[], help="task name (repeatable)")
    parser.add_argument("--group-by", help="group samples by a field inside doc across all tasks")
    parser.add_argument("--report", type=Path, help="also generate an offline report directory")
    parser.add_argument("--lang", choices=("en", "zh"), default="en")
    args = parser.parse_args(argv)
    try:
        if args.report and args.report.resolve() == args.out.resolve():
            raise ValueError("Choose separate paths for CSV and report")
        paired = convert(args.models, args.out, args.metric, args.filter, args.task, args.group_by, args.task_filter)
        print("Paired samples" if paired else "Grouped counts (no paired bootstrap)", args.out)
        if args.report:
            from mixaudit import main as audit
            audit([str(args.out), "--lang", args.lang, "-o", str(args.report)])
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
