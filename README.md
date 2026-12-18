# Does a reusable skill help a language model fill a literature matrix?

CSC5051 Natural Language Processing final project, CUHK-Shenzhen, Fall 2026 — Track A, brief A9, Team 26.

**Question.** A literature matrix records which method scored what, on which dataset and metric. Can a reusable instruction *skill* help a language model fill one cell? "Help" has two parts: the number must be right, and the answer must come back as machine-readable JSON, so it can go into the matrix without a person checking and retyping it. The headline metric, **strictly correct**, counts an answer only when it is valid JSON **and** the number is right.

**Headline result.** The skill fixes the format; accuracy comes from reasoning and model strength.

- One format sentence (Format only) raises valid JSON from 14/30 to 30/30 for Qwen2.5-7B and from 0/30 to 22/30 for Qwen2.5-3B.
- Five rounds of skill revisions, one change per round, did not raise strict accuracy: 7B stays at 6–8/30.
- Claude Haiku and Sonnet with the same skill: about 20/22 strictly correct. Without it they state the right number in prose 21/22 times, but 0 answers are usable.
- Giving 7B room to reason (600-token budget, response prefilled with `Reasoning:`) doubles its test accuracy, 4 → 8/22. Telling it to reason without that room did nothing. 3B cannot use reasoning reliably.

Report: [`report/Paper_to_Matrix_Report.pdf`](report/Paper_to_Matrix_Report.pdf).

## Data

| Split | Queries | Papers | Reference on the selected page | Used for |
|---|---:|---:|---:|---|
| Iteration set ("train") | 30 | 22 | 22/30 | reading errors and writing each revision |
| Test set | 22 | 6 | 22/22 | scoring only; no revision was written from it |

Both come from the human-curated [MetaLead](https://github.com/RoelTim/metalead) annotations (commit `bfe4720e`), papers disjoint. Each query gives one line-numbered page (≤ 7,500 characters); the model returns `{"value":"83.0","lines":["L042"]}`.

## Skill iteration

Every round is **Start + one change**, scored against Start on the iteration set. A change is kept only if it raises strict accuracy; otherwise it is reverted, so rounds do not stack. Round 5 is the final skill.

| Version | Change | Error it targets | Outcome on 7B (iteration set) |
|---|---|---|---|
| Bare | nothing | – | 1/30 strict, 14/30 valid |
| Format only | raw JSON, line IDs, one example | unparseable answers | valid 30/30 |
| Start | + find table → row → copy score | – | 8/30 |
| Round 1 | leave out `±` std. and `*`/`†` marks | `90.32 ± 0.26` makes the JSON invalid | ± gone; 7/30 |
| Round 2 | check row and column before answering | neighbouring cell read | 6/30 |
| Round 3 | fictional worked example of a grouped header | same | valid 29/30, but copies the example's number; 6/30 |
| Round 4 | match Dev/Test and subset qualifiers | wrong split's column | 7/30 |
| Round 5 (final) | one or two quoted line IDs, never a range | `[42]`, `L017`, long line lists | malformed lists 2 → 0; 7/30 |

Strictly correct (valid JSON in parentheses):

| Version | 3B train | 3B test | 7B train | 7B test |
|---|---|---|---|---|
| Bare | 0/30 (0) | 0/22 (2) | 1/30 (14) | 1/22 (14) |
| Format only | 4/30 (22) | 3/22 (22) | 5/30 (30) | 4/22 (22) |
| Start | 3/30 (24) | 1/22 (21) | 8/30 (26) | 3/22 (17) |
| Round 1 | 4/30 (23) | 2/22 (19) | 7/30 (25) | 3/22 (16) |
| Round 2 | 5/30 (24) | 3/22 (22) | 6/30 (23) | 4/22 (20) |
| Round 3 | 4/30 (25) | 1/22 (22) | 6/30 (29) | 4/22 (22) |
| Round 4 | 4/30 (24) | 1/22 (20) | 7/30 (21) | 3/22 (18) |
| Round 5 (final) | 4/30 (25) | 3/22 (22) | 7/30 (27) | 3/22 (20) |

## Four models

Strictly correct, iteration set / test set (out of 30 / 22; 22 / 22 answerable):

| Model | Bare | Format only | Final skill | Format + reasoning | Final + reasoning |
|---|---|---|---|---|---|
| Qwen2.5-3B | 0 / 0 | 4 / 3 | 4 / 3 | 6 / 1 | 9 / 5 |
| Qwen2.5-7B | 1 / 1 | 5 / 4 | 7 / 3 | **12 / 8** | 9 / **8** |
| Claude Haiku | 0 / 0 | 20 / 19 | 19 / 20 | – | – |
| Claude Sonnet | 0 / 0 | 22 / 20 | 20 / 20 | – | – |

- **Reasoning mode** was added *after* seeing the Claude results. 7B Format only + reasoning: +23.3 points on the iteration set (95% CI [+7.4, +40.7]) and +18.2 on the test set (CI [+7.1, +35.7]).
- **Claude** runs in Claude Code (aliases `haiku`, `sonnet`, medium effort), with tools, so it is a qualitative comparison, not a controlled one. Their Bare condition states no output format. They make about 2 tool calls (search, then read) and write 400–1,100 tokens per task; Qwen answers in about 20 tokens.

CIs: paired, paper-clustered bootstrap, 12,000 resamples, seed 29.

## Repository structure

```
README.md                         this file
report/
  Paper_to_Matrix_Report.tex/.pdf the report (NeurIPS-style template, 6-page main text)
  fig_pipeline.pdf, make_figures.py   Figure 1 and the script that draws it
  fig_iteration.pdf, fig_models.pdf   Figures 2 and 3 (copied from experiment/results/report/)
poster/                           poster, talk notes and demo (presented 2026-12-18)
experiment/
  evaluate.py                     runs one model on one split for chosen conditions (--reason = reasoning mode)
  analysis.py                     scoring rules and the paired bootstrap
  make_report_tables.py           rebuilds both tables, numbers.json and Figures 2–3 from stored outputs
  iter_compare.py                 one round vs Start: counts, CI, every changed answer
  case_table.py                   per-query right/wrong table across conditions (writes cases.md)
  build_corpus.py, build_extension.py, restore_frozen.py   build / re-download the frozen inputs
  source_manifest.json, locked_conditions.json, extension_lock.json   frozen splits and SHA-256 digests
  requirements.txt                pinned environment
  modular/                        skill texts
    W1_simple.md                  Start workflow (Format only text is FORMAT_HINT in evaluate.py)
    R1.md … R5.md                 Start + the change of each round; R5 = final skill
  skill/
    format_only/, final/          the same texts as skill folders, for the Claude runs
  agent_loading/                  Claude Code runs
    run_loading_demo.py           runs Haiku / Sonnet on each task in a fresh workspace
    score_loading.py              scores those runs
    results/bonus_train_haiku, bonus_train_sonnet   iteration set
    results/bonus_test_haiku, bonus_test (Sonnet)   test set
  results/                        every model response; each folder has run.log, summary.json, one JSON per condition
    rerun_3b/, rerun_7b/          iteration set: Bare, Format only, Start (+ cases.md error table)
    iter_r1/ … iter_r5/           7B rounds on the iteration set (+ skill_R<n>.md, compare_vs_w1_format.txt)
    train_3b_rounds/              3B rounds 1–5 on the iteration set
    test_7b/, test_7b_rounds/     7B test set: Bare, Format only, Start, final / rounds 1–4
    test_3b/, test_3b_rest/       3B test set: Bare, Format only, Start, round 1 / rounds 2–5
    reason_train_{3b,7b}/, reason_test_{3b,7b}/   reasoning mode, Format only and final skill
    report/                       tables.md, numbers.json, fig_iteration.*, fig_models.*
    _discarded/                   first reasoning attempt without the prefill (7B ignored it); kept, not used
proposal-scaffold/                proposal-stage harness; not used for any reported result
```

`rerun_3b/` and `rerun_7b/` also hold `w1`, `w2` and `w2_format` from an initial 2×3 grid that the report does not use.

**Earlier pilot material, not used in the report:** `experiment/skill/v1`, `skill/v2`, `ablations/`, `blind_rating/`, `DEV_REVISION.md`, the oracle files, `agent_loading/results/second_agent` and `trigger`, and the `results/` folders `heldout`, `extension`, `oracle`, `ablation_*`, `dev_*` with their `*_analysis.json`.

## Reproduce

Rebuild every table and figure from the stored outputs (no inference; needs matplotlib):

```bash
cd experiment && python3 make_report_tables.py
```

Re-download the frozen inputs (iteration set, then test set):

```bash
cd experiment && python3 restore_frozen.py --manifest source_manifest.json --lock locked_conditions.json --out replay_corpus
```

```bash
cd experiment && python3 build_extension.py --out extension_corpus
```

Run one model (Apple Silicon; here 7B on the iteration set, all versions):

```bash
cd experiment && python3 evaluate.py --corpus replay_corpus --lock locked_conditions.json --split test --ablation --conditions bare bare_format w1_format r1_format r2_format r3_format r4_format r5_format --hf-model mlx-community/Qwen2.5-7B-Instruct-4bit --revision c26a38f6a37d0a51b4e9a1eb3026530fa35d9fed --out results/my_run
```

For the test set use `--corpus extension_corpus --lock extension_lock.json`; for 3B use `--hf-model mlx-community/Qwen2.5-3B-Instruct-4bit --revision 4f83f8f146fdf28b512a06562b671d7af4fab457`; add `--reason` for reasoning mode. Run one local model at a time: two at once ran out of memory on a 16 GB machine.

Claude runs (needs a logged-in Claude Code CLI):

```bash
cd experiment/agent_loading && python3 run_loading_demo.py --corpus ../extension_corpus --out results/my_claude --matched 22 --conditions bare format_only final --model sonnet --effort medium --workers 3
```

## Limitations

30 + 22 queries, one greedy run and one page per query, so only large differences are detectable. The iteration set was read many times, and both splits were used in pilot runs before this study. 8 of the 30 iteration-set pages lack the reference. Reasoning mode is one configuration added after the Claude results. Claude model aliases are unpinned.

PDFs are not redistributed; `restore_frozen.py` fetches them and checks their digests. MetaLead states no explicit dataset license.
