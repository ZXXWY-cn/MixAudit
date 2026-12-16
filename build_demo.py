"""Build the self-contained Pages demo using only local CSV snapshots."""
import argparse
from pathlib import Path
from mixaudit import main

EXAMPLES = Path(__file__).resolve().parent / "examples"
PRESETS = {
    "swebench_instances": "SWE-bench Verified · 500 tasks · paired",
    "mmlu_pro": "MMLU-Pro · 14 disciplines · 12,002 tasks",
    "mmlu": "MMLU · 4 equal domains · normalized scores",
    "bbh": "BIG-Bench Hard · 27 tasks · CoT vs direct",
    "evalperf_humaneval": "HumanEval+ · EvalPerf subset (29) · pass@1 by category",
    "mgsm": "MGSM · 11 languages · 250 questions each",
    "mmmu": "MMMU · validation · 6 disciplines · 900 tasks",
    "livecodebench": "LiveCodeBench · 1,055 problems · pass@1 by difficulty",
    "livecodebench_time": "LiveCodeBench · same problems · pass@1 by UTC quarter",
    "swebench_multilingual": "SWE-bench Multilingual · 300 tasks · 41 repos",
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--out", default="mix-report")
    parser.add_argument("--lang", choices=["zh", "en"], default="en")
    args = parser.parse_args()
    presets = iter(PRESETS.items())
    name, label = next(presets)
    argv = [str(EXAMPLES / "swebench_groupings.csv"), "--edits", "--group-by", "repo,repo_size", "--primary-label", label,
            "--lang", args.lang, "-o", args.out, "--simulate", "10000", "--robustness-ci", "1000", "--allocate", "1000", "--certificate", "--joint"]
    for name, label in presets:
        argv.extend(["--bundle", f"{label}={EXAMPLES / (name + '.csv')}"])
    main(argv)
