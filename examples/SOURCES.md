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
