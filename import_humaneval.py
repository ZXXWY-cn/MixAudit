"""Turn single-sample EvalPlus results into paired MixAudit observations."""
import argparse
import csv
import json
import re
from pathlib import Path


def convert(groups, results, destination):
    mapping = {}
    with Path(groups).open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        if next(rows, []) != ["task_id", "group"]:
            raise ValueError("Expected task_id,group")
        for task, category in rows:
            if (not re.fullmatch(r"HumanEval/(0|[1-9][0-9]*)", task) or
                    int(task.split("/")[1]) >= 164 or task in mapping or not category.strip()):
                raise ValueError(f"Invalid or duplicate task/group: {task}")
            mapping[task] = category.strip()
    if len(set(mapping.values())) < 2 or len(results) < 2:
        raise ValueError("Provide at least two groups and two models")
    columns = {}
    for spec in results:
        name, sep, path = spec.partition("=")
        name = name.strip()
        if not sep or not name or name in columns or name in {"task_id", "group"}:
            raise ValueError("Expected unique MODEL=PATH entries")
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        data = raw.get("eval") if isinstance(raw, dict) else None
        if not isinstance(data, dict) or set(data) != set(mapping):
            raise ValueError(f"{name}: eval task IDs must match groups exactly")
        scores = {}
        for task, runs in data.items():
            if not isinstance(runs, list) or len(runs) != 1 or not isinstance(runs[0], dict):
                raise ValueError(f"{name}: expected one completion for {task}")
            statuses = [runs[0].get(k) for k in ("base_status", "plus_status")]
            if any(s not in ("pass", "fail", "timeout") for s in statuses):
                raise ValueError(f"{name}: missing or unknown base/plus status for {task}")
            scores[task] = int(statuses == ["pass", "pass"])
        columns[name] = scores
    with Path(destination).open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["task_id", "group", *columns])
        for task, group in mapping.items():
            writer.writerow([task, group, *(col[task] for col in columns.values())])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups")
    parser.add_argument("results", metavar="MODEL=PATH", nargs="+")
    parser.add_argument("-o", "--out", required=True)
    args = parser.parse_args()
    try:
        convert(args.groups, args.results, args.out)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
