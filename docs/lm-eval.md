# Importing lm-evaluation-harness results

The importer reads existing local outputs with Python 3.9+ and the standard library. It never runs a model. See the [upstream CLI](https://github.com/EleutherAI/lm-evaluation-harness/blob/main/docs/interface.md), [sample fields](https://github.com/EleutherAI/lm-evaluation-harness/blob/main/lm_eval/evaluator.py) and [result writer](https://github.com/EleutherAI/lm-evaluation-harness/blob/main/lm_eval/loggers/evaluation_tracker.py).

## Try it offline

The bundled [synthetic fixture](../examples/lm_eval) has seven questions in two tasks. A leads 4–3 overall. Giving both tasks equal weight puts B ahead 60% to 40%. These are invented outcomes for testing.

```sh
python3 import_lm_eval.py A=examples/lm_eval/A B=examples/lm_eval/B -o paired.csv --report paired-report
```

Open `paired-report/index.html`. To apply weight constraints or change the bootstrap seed, run `python3 mixaudit.py paired.csv --min-ratio 0.5 --max-ratio 2 --seed 123 -o constrained`. Alternatively drop paired.csv into the MixAudit dashboard.

## Generate logs with an installed harness

```sh
lm-eval run --model hf --model_args pretrained=gpt2 --tasks hellaswag,piqa --log_samples --output_path runs/gpt2
lm-eval run --model hf --model_args pretrained=distilgpt2 --tasks hellaswag,piqa --log_samples --output_path runs/distil
python3 import_lm_eval.py GPT2=runs/gpt2 Distil=runs/distil --metric acc -o comparison.csv --report comparison
```

Use one fresh folder per model and run. The importer searches recursively for `samples_TASK_TIMESTAMP.jsonl` or `samples_TASK.jsonl`. Choose the same task versions, evaluation split, few-shot settings and filters. It cannot verify all experiment settings. Check upstream logs before sharing them as they may contain prompts and responses. MixAudit writes only sample IDs, group labels and scores.

- Use two or more unique `MODEL=PATH` arguments. Each task becomes a group. Select a subset with repeated `--task NAME`. The default imports all tasks.
- Select one metric and one filter, e.g. `--metric exact_match --filter strict-match`. Defaults are `acc` and `none`. A missing filter field means `none`. Sample values must be binary. Metrics may differ across tasks. Use separate imports when needed.
- To split a single task, use `--group-by subject` when each sample has a scalar `doc.subject`. Identical field values across tasks merge. At least two groups are required.
- Rows pair by task and integer doc_id, independent of order. The importer compares doc_hash (or a digest of doc if absent), target_hash when present and group. Duplicates or different ID sets fail. A matching results_TIMESTAMP.json with n-samples enables a completeness check. Without it, identical omissions across models cannot be detected.
- Use a new output CSV path each time. Omit `--report` for CSV only. Report folders follow the normal MixAudit overwrite behavior. Use `--lang zh` for Chinese.

## Only have summary JSON?

```sh
python3 import_lm_eval.py A=examples/lm_eval/A/results_2026-01-01T00-00-00.json B=examples/lm_eval/B/results_2026-01-01T00-00-00.json -o grouped.csv --report grouped-report
```

Supply a file instead of a directory for every model. Results must have matching per-task `n-samples.TASK.effective` counts. Only leaf tasks with counts are included, preventing double counting of aggregate groups. Use only binary mean metrics (`acc`, `acc_norm`, `exact_match`) stored as `results.TASK["metric,filter"]`. Rates must yield integral correct counts within 1e-7. Summary files cannot establish sample identity or paired confidence intervals. Perplexity, F1, predictions without scores and leaderboard tables are outside this adapter's scope.

## Replay real logs

This check uses [W&B's published harness outputs](https://github.com/wandb/lm-eval-harness-importer/tree/82fdd9e7a279a558ae2fbc6ddfe9bae1d50bac7d/sample-eval-output). The repository includes [checksums and expected counts](lm-eval-verification.json) only. No upstream prompts or responses are bundled.

```sh
curl -fL https://codeload.github.com/wandb/lm-eval-harness-importer/zip/82fdd9e7a279a558ae2fbc6ddfe9bae1d50bac7d -o wandb-logs.zip
python3 verify_lm_eval.py wandb-logs.zip
```

The verifier compares GPT-4o and GPT-5 sample identities across 47 BIG-Bench simple text editing items and 100 tinyGSM8k items. It checks both strict-match and flexible-extract separately (the same 100 questions). BIG-Bench counts agree with both summary files. tinyGSM8k counts are unweighted, so they should not be compared directly to the published aggregate. This is an importer check only. No model was run and no conclusions about relative model quality should be inferred.

When each task has its own run or filter, select one unique run per task with repeated `--task-filter TASK=FILTER`. This replaces `--task` and `--filter` for samples. From the extracted sample-eval-output directory use the following arguments with the importer.

```sh
python3 /path/to/import_lm_eval.py GPT4o=gpt-4o GPT5=gpt-5 --metric exact_match \
  --task-filter bigbench_simple_text_editing_generate_until=none \
  --task-filter tinyGSM8k=strict-match -o paired.csv --report report
```
