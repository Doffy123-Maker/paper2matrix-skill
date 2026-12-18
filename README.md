# Does a reusable skill improve Paper-to-Matrix extraction?

CSC5051 Natural Language Processing final project, CUHK-Shenzhen, Fall 2026 — Track A, brief A9.

**Question.** A literature matrix records which paper measured which task, on which dataset, with which metric. Does a portable Agent Skill folder — a short description, instructions and optional scripts — make a model more reliable at returning a specified proposed-method score from a paper page, and what does it cost in tokens? We compare Bare (the model with no skill), Skill v1, and Skill v2 revised from development failures only, at a matched budget.

**Headline result.** On 30 held-out queries from 22 papers, Bare / Skill v1 / Skill v2 produced **0 / 7 / 21 valid responses** and **0 / 3 / 5 strict exact matches**, of which **0 / 1 / 3** also cited a line containing the value. Under a formatting-relaxed check the numeric counts were **5 / 4 / 5**. **The skill improved output parseability; it did not improve extraction accuracy.** Post-hoc ablations locate the effect precisely. A 2 x 2 over instruction content shows that **Format only** (Bare plus the format requirement as one sentence) — 44 tokens per query against Skill v2's 312 — reaches **22 valid responses and 4 strict exact**, while **Workflow only** (the skill's extraction workflow *without* the format requirement) reaches **2 valid and 0 exact**, a difference against Bare of exactly +0.000. **The measurable benefit of this skill is its output contract, not its extraction workflow.** On a separately frozen extension split of 22 queries from six new papers, Format only and Skill v2 solve **the identical three queries** (paired difference +0.000, CI [0, 0]) and Format only is valid 22/22 against Skill v2's 17/22. A third ablation withholds the page entirely: the model answers 14 of 30 times and is **never** correct, so nothing in the table is attributable to memorised training data. A fourth hands every query a page that provably contains the answer: strict exact rises from 4 to **8** for Format only and from 5 to **8** for Skill v2, so **about half of the apparent extraction error was retrieval error** — and under the formatting-relaxed check Bare, Format only and Skill v2 then recover **the same eight numbers**. Given the right page, the instruction text does not change which number this model reads; it changes only whether the answer comes back in a form a program can accept.

**On a larger model the picture changes (post-hoc, 2026-12-17).** Rerunning all five conditions on `Qwen2.5-7B-Instruct-4bit` with the same 30 queries, pages, decoding and budget, **Skill v1 finds 11/30 correct numbers under the relaxed check, against 5/30 for Bare and for Format only** (+20.0 points against each, 95% CI [6.5, 36.7] and [6.2, 37.9]). Skill v2, which was revised from the 3B model's development failures, finds only 4/30 and loses five of Skill v1's strict matches (−16.7 points, CI [−29.0, −6.2]). So "the skill only fixes format" holds for the 3B model, not in general: whether a skill raises correctness depends on the model and on which model the skill was revised for. One run, 30 queries, post-hoc; details in [experiment/README.md](experiment/README.md#post-hoc-model-size-the-same-queries-on-qwen25-7b).

Main table, 30 held-out queries from 22 papers (model `Qwen2.5-3B-Instruct-4bit`, local, revision `4f83f8f1`):

Condition names: **Bare** adds nothing. **Format only** is Bare plus the format requirement of Skill v2, as one sentence. **Workflow only** is Bare plus the workflow of Skill v2, without the format requirement. **Skill v2** has both. **Skill v1** has the workflow and only a vague "return the JSON" line.

| Condition | Valid | Answered | Strict exact | Exact with evidence | Relaxed numeric | Added tokens / query |
|---|---:|---:|---:|---:|---:|---:|
| Bare | 0/30 | 0/30 | 0/30 | 0/30 | 5/30 | 0 |
| Format only *(post-hoc)* | 22/30 | 22/30 | 4/30 | 2/30 | 4/30 | 44 |
| Workflow only *(post-hoc)* | 2/30 | 1/30 | 0/30 | 0/30 | 4/30 | 204 |
| Skill v1 | 7/30 | 6/30 | 3/30 | 1/30 | 4/30 | 198 |
| Skill v2 | 21/30 | 21/30 | 5/30 | 3/30 | 5/30 | 312 |

Replication on a separately frozen extension split, 22 queries from six papers recovered from the original build's download failures (same model `Qwen2.5-3B-Instruct-4bit`):

| Condition | Valid | Strict exact |
|---|---:|---:|
| Bare | 2/22 | 0/22 |
| Format only | **22/22** | 3/22 |
| Workflow only | 1/22 | 0/22 |
| Skill v1 | 8/22 | 0/22 |
| Skill v2 | 17/22 | 3/22 |

Same 30 held-out queries on two model sizes (counts out of 30; the 7B run is post-hoc, revision `c26a38f6`):

| Condition | 3B valid | 3B strict exact | 3B relaxed | 7B valid | 7B strict exact | 7B relaxed |
|---|---:|---:|---:|---:|---:|---:|
| Bare | 0 | 0 | 5 | 14 | 1 | 5 |
| Format only | 22 | 4 | 4 | 30 | 5 | 5 |
| Workflow only | 2 | 0 | 4 | 21 | 5 | 7 |
| Skill v1 | 7 | 3 | 4 | 24 | **9** | **11** |
| Skill v2 | 21 | 5 | 5 | 27 | 4 | 4 |

Oracle-retrieval ablation, the same 30 held-out queries with the page chosen by a retriever allowed to see the reference value (same model `Qwen2.5-3B-Instruct-4bit`; 22 excerpts copied verbatim, 8 repaired, 0 unrecoverable):

| Condition | Valid | Strict exact | Relaxed numeric | Retrieval loss recovered |
|---|---:|---:|---:|---|
| Bare | 0/30 | 0/30 | **8/30** | +0.000, CI [0.000, 0.000] |
| Format only | **24/30** | **8/30** | **8/30** | +0.133, CI [+0.032, +0.259] |
| Skill v1 | 8/30 | 4/30 | 7/30 | +0.033, CI [+0.000, +0.103] |
| Skill v2 | 22/30 | **8/30** | **8/30** | +0.100, CI [+0.000, +0.212] |

Agent-loading demo, the same skill folder in a host that implements the standard (Claude Code CLI, model alias `sonnet`, run 2026-12-04, 20 tasks, reported separately from the table above and never pooled with it):

| Observation | Result |
|---|---|
| Skill loaded on matched tasks | **10/10** |
| Skill loaded on controls (5 near-miss on the same file, 5 unrelated) | **0/10** |
| Token cost: always-on `description` / full `SKILL.md` at load | **48 / 307** (against +312 charged unconditionally in the table above) |
| Bundled `scripts/check_answer.py` executed | **0/20** |
| Strict output-contract compliance on the matched probes | 5/10 |

**Bonus condition — all three conditions in that second agent** (same host and model alias `sonnet`), on the full 30 held-out probes:

| | `bare` | `v1` | `v2` |
|---|---:|---:|---:|
| skill loaded | 0 (none installed) | **30/30** | **30/30** |
| **strictly valid** | **0** | **0** | **10** |
| strict exact | 0 | 0 | **8** |
| states the correct number, answerable probes | **22/22** | **22/22** | 20/22 |

The main finding replicates in a different agent entirely. A frontier model that loads the skill on
demand and has Grep, Read and Bash already finds the number without any skill — 22 of 22 answerable
probes — and what the skill adds is that the answer comes back parseable: `bare` and `v1` are
strictly valid **zero** times, `v2` ten times in thirty. `v1` loads on every probe and changes
nothing a program can use, so it is the skill's step 4, not the loading mechanism, that does the
work. `bare` here has no output contract at all, unlike the main table's `bare`, so that column is
not comparable across the two tables.

The description really is the trigger, and the skill's cost at load is about a quarter of what the
main table charges on a workload where one task in ten matches. But the skill ships a validator its
own `SKILL.md` never tells the agent to run, and the output contract is violated half the time even
here — the one change a v3 should make.

**Models.** The three-condition table and all four ablations used the same frozen local checkpoint `mlx-community/Qwen2.5-3B-Instruct-4bit` (revision `4f83f8f1`), the same line-numbered page excerpt, the same JSON output contract, one generation call per query and a 120-new-token cap. Reference labels come from the public MetaLead release (EACL 2026), pinned at commit `bfe4720e`. The two second-agent runs instead used the Claude Code CLI at its `sonnet` alias, which the vendor resolves to a current version and we could not pin; those numbers are therefore a host-and-model observation, not a replication at a fixed checkpoint, and they are never pooled with the table above.

## Deliverables

| Deliverable | Where |
|---|---|
| Research report | [report/Paper_to_Matrix_Report.pdf](report/Paper_to_Matrix_Report.pdf) (LaTeX source beside it; figures from [report/make_figures.py](report/make_figures.py)). Follows the course report template; the main text is kept within 6 pages, so the pseudocode and skill-loading details are in Appendix A |
| Poster (A2) | [poster/Team26_Poster.pdf](poster/Team26_Poster.pdf), editable [poster/Team26_Poster.pptx](poster/Team26_Poster.pptx), built on the course template |
| Four-minute talk | [poster/Four_Minute_Presentation.pdf](poster/Four_Minute_Presentation.pdf) |
| Recorded demo run (30 s video) | [poster/demo_recording.mp4](poster/demo_recording.mp4) |
| Live demo for the poster session | [poster/live_demo.py](poster/live_demo.py): `python3 poster/live_demo.py` (Apple Silicon), or `--replay` for the recorded responses on any machine |
| Skill folders (SKILL.md, scripts, examples) | [experiment/skill/](experiment/skill/) |
| Eval suite and all model outputs | [experiment/](experiment/) |
| Three-condition table | [experiment/results/heldout_analysis.json](experiment/results/heldout_analysis.json) |
| Post-hoc ablations (2 x 2, extension, contamination, oracle) | [experiment/README.md](experiment/README.md) |
| Bonus: the skill in a second agent | [experiment/agent_loading/](experiment/agent_loading/README.md) |
| Blinded rubric (group review of 60 responses; no inter-rater alpha) | [experiment/blind_rating/](experiment/blind_rating/README.md) |
| "When not to use it" | [WHEN_TO_USE.md](experiment/skill/v2/paper-to-matrix/WHEN_TO_USE.md) |

## Repository layout

```
experiment/             the study: data manifest, skills, evaluator, scorer, every model response
  skill/v1, skill/v2    the two skill versions under test
  build_corpus.py       builds the frozen corpus from the pinned MetaLead release
  evaluate.py           runs the three conditions at a matched budget
  analysis.py           scores recorded responses and writes the result tables
  results/              every model response, per condition and split, plus the summaries
  ablations/            instruction variants used only by the post-hoc conditions
  agent_loading/        the same skill folder in a host that implements Agent Skills
  source_manifest.json, locked_conditions.json   frozen inputs, split and instruction hashes
poster/                 poster, four-minute talk (Chinese) and the demo
report/                 the report and its LaTeX source
proposal-scaffold/      proposal-stage Claude harness; NOT used for the reported results
```

`proposal-scaffold/` holds an earlier agent harness and scoring suite written for the original proposal: a Claude-based agent tool loop that loads a skill through `read_skill_file` / `run_skill_script`, a matrix-level scorer, an annotator-agreement gate and a cost model. The reported experiment does not use it. It is kept because it records the design the proposal committed to and why each part changed; see [proposal-scaffold/README.md](proposal-scaffold/README.md).

## Reproduce the main table

From the recorded outputs, with no model inference and no network (Python 3.13):

```bash
cd experiment && python3 analysis.py --runs results/heldout --out replay_analysis.json && cmp replay_analysis.json results/heldout_analysis.json
```

Fresh inference on Apple Silicon, which downloads the pinned checkpoint and restores the frozen inputs by hash:

```bash
cd experiment && python3 -m pip install -r requirements.txt
```

```bash
cd experiment && python3 restore_frozen.py --manifest source_manifest.json --lock locked_conditions.json --out replay_corpus
```

```bash
cd experiment && python3 evaluate.py --corpus replay_corpus --out new_holdout --split test --conditions bare v1 v2 --lock locked_conditions.json && python3 analysis.py --runs new_holdout --out new_analysis.json
```

## Reproducibility checklist

| Required | Where |
|---|---|
| Public repository, README stating the question and the headline number | this file |
| Environment file and exact model version | `experiment/requirements.txt`; checkpoint `mlx-community/Qwen2.5-3B-Instruct-4bit` revision `4f83f8f1`, pinned in `evaluate.py` and recorded in every `summary.json` |
| Evaluation inputs, or a script that downloads them, plus the frozen held-out split | `source_manifest.json` records per-paper split membership, source URLs, SHA-256 digests and the reason each excluded paper was dropped; `restore_frozen.py` re-fetches them; `locked_conditions.json` pins the held-out inputs and both instruction versions |
| Commands that reproduce the main table, and a replay script for trace-based metrics | above; `analysis.py` recomputes every reported number from the stored responses |

Paper PDFs are not redistributed: the manifest records their source locations and digests, and `restore_frozen.py` fetches them at replay time. Upstream paper terms apply. The pinned MetaLead repository states no explicit dataset license, so the public annotations are retrieved at replay time rather than copied here.

## What this result does not show

One proposed score per query, one candidate page per query, two sizes of one model family (the 7B run post-hoc and run once), one decoding configuration. Full-paper discovery and strongest-baseline extraction are not evaluated; the second agent is shown only at an unpinned `sonnet` alias, without a confidence interval. The reference value appeared somewhere in only 22 of the 30 supplied pages, so page selection bounds what any condition could have scored.
