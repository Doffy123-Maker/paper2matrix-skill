# proposal-scaffold/ — not used for the reported results

This folder is the harness the project proposal committed to, written before the experiment was run. **No number in the report, the poster or the root README comes from this code.** The study that is actually reported is in `../experiment/`, and the report and poster are in `../report/` and `../poster/`.

It is kept for two reasons: it records what the proposal promised and why each part was changed, and it is itself part of the project's work record.

## What is here

| Path | What it is |
|---|---|
| `harness/run.py` | An agent tool loop. The model is given two tools, `read_skill_file` and `run_skill_script`, and decides for itself when to open a skill file — the progressive-disclosure behaviour the Agent Skills standard describes. Skill-load tokens are counted separately from task tokens by differencing `count_tokens` calls. `bare` runs the identical loop with an empty skill list, so the skill is the only difference between conditions. |
| `harness/prompts/agent_v1.md` | One prompt shared by every condition; only the skills block differs. |
| `eval/score.py` | Matrix-level scorer: field P/R/F1 over task, rows, baseline, value and limitations, numeric exact match grounded in the source text, ungrounded-value rate, schema validity. |
| `eval/agreement.py` | Krippendorff's α plus pairwise row F1 between two independent human annotators, with a PASS gate. |
| `eval/cost.py` | Per-call and per-run API cost from traces, and a projection against a spend cap. |
| `eval/schema.json` | The matrix schema shared by the prompt, the scorer and the gold files. |
| `scripts/collect_arxiv.py` | Builds a paper pool from the arXiv API, screens it by length and by the presence of a results table, and freezes a dev / held-out split with a PDF SHA-256 for each paper. |
| `config.yaml`, `config.sonnet.yaml` | Pinned model, budget, data rules and seeds; the Sonnet file overrides only the model, its prices and its conditions. |
| `harness/tests/`, `eval/tests/` | 27 tests over the loop, the scorer, the agreement gate and the cost model, all with fake clients and fixtures — no API calls. |

```bash
cd proposal-scaffold && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-lock.txt
```

```bash
cd proposal-scaffold && .venv/bin/python harness/tests/test_loop.py && .venv/bin/python eval/tests/test_eval.py && .venv/bin/python eval/tests/test_cost.py
```

## Why the reported experiment does not use it

| Proposal design | What was run instead | Why |
|---|---|---|
| Claude Haiku 5.5 as the main model, Sonnet 5.5 as a second model, both through the Anthropic API | One frozen local checkpoint, `mlx-community/Qwen2.5-3B-Instruct-4bit` | No API spend was needed, and the comparison runs offline and replays exactly. Brief A9 fixes no model: it requires the same model and the same budget across the three conditions, which the reported run satisfies. |
| 40 arXiv papers from 2026, cs.CL / cs.CV, with gold matrices annotated by two of us and accepted only at Krippendorff's α ≥ 0.667 and annotator row F1 ≥ 0.8 | 30 held-out queries over 22 papers, labelled by the public MetaLead release (EACL 2026) | Hand annotation was the schedule's critical path and was not started in time. Public expert annotations remove the annotator from the loop entirely, which satisfies the brief's blinded-rating requirement more strictly than our own gate would have: nothing in the scoring path can see which condition produced an output. The cost is that MetaLead covers 2019–2020 papers, so training-data contamination cannot be ruled out, where a 2026-only pool would have avoided it. |
| A whole literature-matrix entry per paper: task, result rows, strongest baseline, values, limitations | One specified proposed-method score per query, as `{"value", "lines"}` | MetaLead labels a single proposed result per query. The narrower unit is scored exactly rather than through fuzzy name matching, at the price of not testing strongest-baseline selection or limitation extraction. |
| The skill loaded on demand by the agent through `read_skill_file` | `SKILL.md` appended to the system prompt on every call | A 3B model has no reliable tool-use loop. This is the clearest gap against brief A9, which defines a skill as a folder an agent loads only when a task matches; the report states it as a limitation. |
| Skill v2 in Claude Code as a cross-harness transfer test | Not run | Brief A9 lists the second agent as a bonus condition. |

The decision log for the proposal-stage design is in the git history of this folder's READMEs (`harness/README.md`, `eval/README.md`, `data/README.md`, `scripts/README.md`), which state each choice with its reason.
