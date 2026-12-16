## SWE-bench Verified (`swebench.csv` & `swebench_instances.csv`)

仓库等权会放大小样本影响，尤其是仅有一题的 Flask。`swebench_instances.csv` 为 `swebench.csv` 对应的逐题 0/1 原始结果（500 题，12 个仓库，11 个模型），按仓库汇总后与 `swebench.csv` 完全一致。数据来源为 SWE-bench/experiments 的同批公开提交，下列链接按列顺序列出：

- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_claude-4-5-haiku-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_claude-4-5-opus-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_claude-4-5-sonnet-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_claude-4-6-opus/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_deepseek-3-2-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_gemini-3-flash-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_glm-5-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_gpt-5-2-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_gpt-5-mini/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_kimi-k2-5-high/per_instance_details.json
- https://github.com/SWE-bench/experiments/blob/main/evaluation/verified/20260217_mini-v2.0.0_minimax-2-5-high/per_instance_details.json

## MMLU-Pro (`mmlu_pro.csv`)

Cross-domain sensitivity dataset covering 14 academic disciplines and **12,002 shared questions** across 6 official 5-shot evaluations from `TIGER-AI-Lab/MMLU-Pro`.

- **Shared-question filter & deterministic scoring**: Retaining the exact intersection of `question_id`s where all 6 runs share identical `category`, `options`, and `answer` (12,002 questions). Each question is scored deterministically as `pred == answer` (unextracted `pred: null` entries are counted as incorrect rather than randomly guessed). Descriptive sensitivity study only; not an official leaderboard.
- Source files in `TIGER-AI-Lab/MMLU-Pro/eval_results/` (in column order):
  - `gpt-4o-2024-08-06`: https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/eval_results/model_outputs_gpt-4o-2024-08-06_5shots.zip
  - `claude-3-5-sonnet`: https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/eval_results/model_outputs_claude-3-5-sonnet-20241022_5shots.json.zip
  - `gemini-1.5-pro-002`: https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/eval_results/model_outputs_gemini-1.5-pro-002_5shots.zip
  - `deepseek-chat-v2.5`: https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/eval_results/model_outputs_deepseek-chat-v2_5_5shots.zip
  - `claude-3-5-haiku`: https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/eval_results/model_outputs_claude-3-5-haiku-20241022_5shots.json.zip
  - `gemini-1.5-flash-002`: https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/eval_results/model_outputs_gemini-1.5-flash-002_5shots.zip

## Additional public results · v0.5

These CSVs contain aggregate statistics only. Cite the original evaluations as well as MixAudit. The project MIT license covers the software. Upstream terms still apply to third-party material. No prompts, solutions, images or test cases are bundled. Each preset is a separate experiment. Columns can represent different prompting strategies for the same model.

| Snapshot | Source and calculation |
|---|---|
| [MMLU](mmlu.csv) | [Hendrycks et al., test leaderboard](https://github.com/hendrycks/test#test-leaderboard). Four broad areas, 11 non-random entries. Multiply reported percentages by 10 and assign 1,000 units per area. Baseline is the macro average of four rounded scores. It differs from the published test-weighted average. |
| [BIG-Bench Hard](bbh.csv) | [BBH outputs](https://github.com/suzgunmirac/BIG-Bench-Hard/tree/9ee07bd481feebf959a6b59d61ea57bdcf30964d/code-davinci-002-outputs). 27 task files including variants, 6,511 evaluations. Compare CoT and direct prompting of code-davinci-002. Multiply each metrics file's accuracy by the corresponding output count and divide by 100. All counts are integral. |
| [HumanEval+ subset](evalperf_humaneval.csv) | [EvalPerf results](https://github.com/evalplus/evalplus.github.io/tree/87418456d3a8c2bc6265f24ff91d2dd0e7993f4b/results/evalperf) and [selection protocol](https://arxiv.org/html/2408.06450v1). Only the 29 common HumanEval IDs from Gemini 1.5 Pro 002 and GPT-4o 2024-08-06, temperature 1. Sum the reported pass@1 percentages with 100 units per problem. This measures correctness on a selected subset. It cannot estimate the full 164-task leaderboard or execution efficiency. Categories below are local annotations. |
| [MGSM](mgsm.csv) | [Shi et al., Table 3](https://arxiv.org/pdf/2210.03057#page=5), native exemplars. Eight model and prompting combinations. Multiply percentages by 2.5 to recover correct counts per 250. The 11 languages translate the same 250 questions. Treat the rows as language conditions, never as independent samples for confidence intervals. |
| [MMMU](mmmu.csv) | [Yue et al., Appendix A, Tables 4–9](https://arxiv.org/html/2311.16502v3#A1). Validation overall by discipline for eight systems. For each reported percentage the unique integer correct count reproduces that percentage to one decimal place. 900 validation items. |
| [LiveCodeBench difficulty](livecodebench.csv) and [quarter](livecodebench_time.csv) | [Official code generation results](https://github.com/LiveCodeBench/LiveCodeBench.github.io/blob/f186ab5041d6b768733b8ae8145151c867942134/build/performances_generation.json). Three model series with identical 1,055 keys (platform, question ID, difficulty, timestamp). Sum pass@1 percentages divided by 10 using 10 units per problem. Quarter uses UTC milliseconds. Boundary quarters may be partial. Both views use the same items. |
| [SWE-bench Multilingual](swebench_multilingual.csv) | [Official experiments](https://github.com/SWE-bench/experiments/tree/main/evaluation/multilingual). Four submissions named `20260213_mini-v2.0.0a0_<column>`. All share 300 instance IDs. Sum `resolved` from per_instance_details.json by repository prefix before the final hyphen. 41 groups. |

### HumanEval+ import

Our subset categories use these HumanEval ID suffixes.

- Numbers — 4, 24, 31, 36, 49, 59, 85, 121
- Text — 16, 51, 54, 64, 74, 86, 89, 113, 119, 149
- Collections — 9, 0, 20, 26, 33, 34, 37, 58, 87, 90, 120

For your own evaluation, prepare a CSV headed `task_id,group` with one row such as `HumanEval/0,Collections` for every evaluated ID. Use at least two categories and two matching [EvalPlus](https://github.com/evalplus/evalplus) JSON reports. The importer reads the eval object, requires one completion per ID with base_status and plus_status, and scores 1 only when both pass. It never executes generated code. Supply all 164 IDs to audit the full benchmark. Use the same dataset revision and decoding settings.

```sh
python3 import_humaneval.py groups.csv A=a_eval_results.json B=b_eval_results.json -o paired.csv
python3 mixaudit.py paired.csv -o human-report
```

## SWE-bench grouping comparison

[swebench_groupings.csv](swebench_groupings.csv) copies the IDs, 500 outcomes per model and repository labels from swebench_instances.csv above. The group column is renamed repo. The added repo_size field bins the number of items per repository into small (1–9), medium (10–49) and large (50+). This is a second view of the same snapshot.
