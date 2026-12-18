# experiment/

The study itself: three conditions, one model, one matched budget, scored against public human annotations.

## What is compared

| Condition | What the model is given |
|---|---|
| `bare` | The query, one line-numbered page excerpt, and the shared JSON output contract |
| `v1` | The same, plus `skill/v1/paper-to-matrix/SKILL.md` |
| `v2` | The same, plus `skill/v2/paper-to-matrix/SKILL.md`, revised from development failures only |

Every condition uses the same frozen checkpoint `mlx-community/Qwen2.5-3B-Instruct-4bit` (revision `4f83f8f1`), greedy decoding, **one generation call per query** and a **120-new-token cap**. The only thing that varies is the instruction text. Runtime is reported separately from the budget.

## Task

Given a query naming the task, train and test dataset, metric, and sometimes a table number, return the authors' proposed-method score and the line IDs where it appears:

```json
{"value": "43.2", "lines": ["L042"]}
```

`{"value": null, "lines": []}` is the allowed abstention. The model sees one candidate page, capped at 7,500 characters: the annotated table caption page when it is found, otherwise the page ranked highest by lexical overlap with the query labels and numeric density. The reference value is held out of retrieval and of the prompt.

## Data

Public MetaLead annotations (EACL 2026), pinned at commit `bfe4720e`. Of 43 annotated source documents, 26 had reachable source material and at least one eligible score; eligibility requires a unique proposed value at the queried scope. A hashed paper order put **4 papers / 8 queries** in development and **22 papers / 30 queries** in the held-out split. Papers are split before queries, so no paper appears in both.

`source_manifest.json` records split membership, source URLs, SHA-256 digests and the reason every excluded paper was dropped. PDFs are not redistributed; `restore_frozen.py` re-fetches them by hash. `locked_conditions.json` pins the held-out inputs and the SHA-256 of both instruction versions, so neither skill can be edited after the held-out run without the lock failing.

## Results (held-out, 30 queries)

| Condition | Valid | Answered | Strict exact | Exact with evidence | Relaxed numeric |
|---|---:|---:|---:|---:|---:|
| bare | 0 | 0 | 0 | 0 | 5 |
| v1 | 7 | 6 | 3 | 1 | 4 |
| v2 | 21 | 21 | 5 | 3 | 5 |

Skill cost: +198 input tokens per query for v1, +312 for v2. Development split, for reference: valid 0/8, 2/8, 6/8 and exact 0/8, 1/8, 2/8.

**Reading of the result.** The skill raised the share of responses a program can parse and check. It did not raise the share of correct numbers: under the formatting-relaxed check bare and v2 both recover 5. `DEV_REVISION.md` records what v1 got wrong on development and what v2 changed in response. The ablation below shows that the parseability gain is not specific to the skill.

## Post-hoc ablations: a 2 x 2 over instruction content

Added 2026-12-04, **after** the pre-registered held-out run, and reported as post-hoc. Skill v2 mixes two kinds of instruction: how to *find* the number (steps 1-3: locate the table, identify the proposed method, map grouped headers, ignore significance marks) and how to *format* the answer (step 4 and the worked example). Two derived conditions separate them on the same frozen 30 queries:

- **`bare_format`** — the `bare` prompt plus one sentence of output contract and nothing else:
  > Output raw JSON only, with no Markdown fences, no copied line text and no commentary. Put only line identifiers in the evidence array. Example: `{"value":"83.0","lines":["L042"]}`
- **`v2_workflow_only`** — skill v2 verbatim with step 4 and the worked example deleted. Steps 1-3 are unchanged; the output contract is then only what `BASE` already states for every condition.

| | **No format instruction** | **With format instruction** |
|---|---|---|
| **No workflow** | `bare` — valid 0, exact 0 | `bare_format` — valid 22, exact 4 |
| **With workflow** | `v2_workflow_only` — valid 2, exact 0 | `v2` — valid 21, exact 5 |

Full table, with the skill's own token cost:

| Condition | Valid | Answered | Strict exact | Exact with evidence | Relaxed numeric | Added tokens / query |
|---|---:|---:|---:|---:|---:|---:|
| bare | 0 | 0 | 0 | 0 | 5 | 0 |
| **bare_format** | **22** | **22** | **4** | **2** | 4 | **44** |
| **v2_workflow_only** | **2** | **1** | **0** | **0** | 4 | **204** |
| v1 | 7 | 6 | 3 | 1 | 4 | 198 |
| v2 | 21 | 21 | 5 | 3 | 5 | 312 |

Paired, paper-clustered bootstrap (12,000 resamples, seed 29) on strict exact match:

| Contrast | Mean difference | 95% CI | Fixed | Regressed |
|---|---:|---|---:|---:|
| bare_format − bare | +0.133 | [+0.000, +0.300] | 4 | 0 |
| **v2_workflow_only − bare** | **+0.000** | **[+0.000, +0.000]** | 0 | 0 |
| v1 − bare | +0.100 | [+0.000, +0.250] | 3 | 0 |
| v2 − bare | +0.167 | [+0.033, +0.333] | 5 | 0 |
| v2 − bare_format | +0.033 | [−0.074, +0.148] | 2 | 1 |
| v1 − bare_format | −0.033 | [−0.154, +0.069] | 1 | 2 |

**What this shows.** The effect is entirely the output contract.

- **Format alone**, 44 tokens per query, reaches 22 valid responses and 4 exact — more valid responses than skill v2 itself, at one seventh of v2's token cost.
- **Workflow alone**, 204 tokens per query, reaches 2 valid responses and **zero** exact. Against `bare` the difference is exactly 0.000 with a degenerate interval: it did not fix or break a single query. Telling this model how to read a results table, without telling it how to shape the answer, buys nothing measurable.
- **Both together** (v2) give 21 valid and 5 exact, no better than format alone within noise (+0.033, CI [−0.074, +0.148]).

So the skill's measurable contribution is its output contract, not its extraction workflow, and there is no sign of an interaction between the two. Skill v1, at 198 tokens per query, is slightly *worse* than the 44-token sentence.

The conditions do not solve identical queries — v2 and `bare_format` agree on 3 of the queries they get right, v2 uniquely gets 2 and `bare_format` 1 — so this is not a claim that the workflow text is inert in every respect, only that at n = 30 no accuracy difference is distinguishable from noise.

### Corrected for the retrieval ceiling

The reference value appears on the supplied page for only 22 of the 30 queries; the other 8 are unanswerable from what the model was given. Restricted to those 22:

| Condition | Valid | Strict exact | Exact rate |
|---|---:|---:|---:|
| bare | 0 | 0 | 0.0% |
| bare_format | **18** | 4 | 18.2% |
| v2_workflow_only | 2 | 0 | 0.0% |
| v1 | 6 | 3 | 13.6% |
| v2 | 15 | 5 | 22.7% |

The ordering is unchanged, and `bare_format` produces *more* valid responses than v2 on the answerable subset (18 against 15). Even with the retrieval ceiling removed, the best condition reads fewer than a quarter of the available cells correctly.

### Multiple comparisons

Six paired contrasts are reported above over five conditions, with no correction for multiple testing; the intervals are descriptive. The one conclusion drawn from them — that the output contract accounts for the effect — rests on the two extreme cells (`bare_format` at 22 valid, `v2_workflow_only` at 0 exact), not on a borderline interval.

## Replication on an extension split

Seven of the 17 papers the original build dropped were dropped for a failed PDF fetch (six `URLError`, one HTTP 403), not for ineligibility. Six are reachable again. `build_extension.py` rebuilds exactly those papers with the same rules and freezes them as a **separate** split: 22 probes across 6 papers, none of which appears in dev or test.

**Why a separate split and not a bigger one.** `build_corpus.py` orders eligible papers by a hash of the paper id and takes the first 4 as development and the next 30 as held-out. Adding papers re-orders that list, which can move a development paper into the held-out set — and development papers are the ones v2 was revised on. The extension is therefore scored on its own, with its own manifest and lock (`extension_manifest.json`, `extension_lock.json`), and is never merged into the pre-registered comparison.

| Condition | Valid | Strict exact | Relaxed numeric | Added tokens / query |
|---|---:|---:|---:|---:|
| bare | 2 | 0 | 2 | 0 |
| **bare_format** | **22** | **3** | 3 | 44 |
| v2_workflow_only | 1 | 0 | 1 | 204 |
| v1 | 8 | 0 | 2 | 198 |
| v2 | 17 | **3** | 3 | 312 |

| Contrast | Mean difference | 95% CI | Fixed | Regressed |
|---|---:|---|---:|---:|
| bare_format − bare | +0.136 | [+0.042, +0.227] | 3 | 0 |
| v2 − bare | +0.136 | [+0.042, +0.227] | 3 | 0 |
| **v2 − bare_format** | **+0.000** | **[+0.000, +0.000]** | 0 | 0 |
| v2_workflow_only − bare | +0.000 | [+0.000, +0.000] | 0 | 0 |
| v1 − bare | +0.000 | [+0.000, +0.000] | 0 | 0 |

**The held-out finding replicates, and sharpens.** On 22 queries from six papers that no condition had ever seen:

- `bare_format` and `v2` solve **the same three queries** — not an equal count, the identical set. The paired difference is exactly zero with no query fixed and none broken.
- `bare_format` reaches **22 of 22 valid responses**, against v2's 17, for 44 tokens per query instead of 312.
- The workflow without the output contract again changes nothing against `bare` (+0.000), and skill v1 scores **zero** exact matches here.
- Both contrasts that exclude zero (`bare_format − bare` and `v2 − bare`) are the same +0.136, which is the format sentence's effect appearing twice.

Nothing in the main run's conclusion depends on the particular 30 queries: on fresh papers the one-sentence output contract reproduces the whole skill, exactly.

## Post-hoc ablation: is the answer read off the page, or recalled?

MetaLead covers 2019–2020 papers, which the model may have seen in training, so a correct answer could in principle be recall rather than extraction. `memory_probe.py` asks for the same 30 held-out values with **no excerpt supplied** — same model revision, same greedy decoding, same one-call 120-token budget, the query fields plus the arXiv ID, and an explicit instruction to return `null` rather than guess.

| | Count |
|---|---:|
| Queries | 30 |
| Answered with a number | 14 |
| Abstained | 16 |
| **Correct without the page** | **0** |

**No evidence of contamination.** The model never produced a correct value from memory, and none of the queries that `bare_format`, v1 or v2 got right is recoverable without the page. Every correct answer in the main table required reading the supplied excerpt.

The wrong answers are informative about the failure mode. Despite "Do not guess", the model answered half the time, and its numbers cluster on values typical of the metric rather than of the paper: BLEU guesses of 31.2, 31.4, 31.5 and 31.9 against golds of 35.5, 29.6, 43.8 and 41; accuracy guesses of 81.6, 81.52, 81.92 and 81.9 against golds of 82.49, 0.809, 86.5 and 97.46. It is sampling from a prior over the metric, not recalling a paper. The same reflex is the likely source of the ungrounded values in the main run: 14 of v2's 16 wrong answers cite no line containing the number they report.

**Integrity of the pre-registered comparison.** The hashes of `bare`, `v1` and `v2` in `locked_conditions.json` are unchanged and still verified on every held-out run; `evaluate.py` refuses any condition absent from the lock unless `--ablation` is passed, and then prints that it is not pre-registered. The ablation reuses the same frozen test input, the same model revision, the same one-call 120-token budget. Its own instruction text and hash are recorded separately in `ablation_conditions.json`.

## Post-hoc ablation: oracle retrieval, or how much of the error is turning to the wrong page

Added 2026-12-04, after the pre-registered run, and reported as post-hoc.

Every condition sees one page excerpt chosen by `build_corpus.py` from the table caption or, failing that, from lexical overlap. On 8 of the 30 held-out queries the reference value is not inside that excerpt, so a wrong answer there is a **retrieval** failure and is indistinguishable in the main table from an **extraction** failure. `build_oracle.py` rebuilds the same 30 queries with a retriever that is allowed to see the reference value, changing nothing else — same model, same budget, same instruction texts, same scorer. A query whose frozen excerpt already contains the value is copied verbatim, so every change comes from the 8 repaired queries alone.

**First result, before any model is run: all 8 misses are recoverable.** In every case the value is printed on another page of the same PDF, and 7 of the 8 are queries with no annotated table number, i.e. the lexical fallback. The one caption-located miss is `2105.03654`, where the Table 1 caption sits on page 5 and the table body on page 7. Not one of the 8 is a case of the number being absent from the extractable text, so page selection — not PDF parsing — is the whole of the retrieval loss.

| Condition | Valid | Answered | Strict exact | Exact with evidence | Relaxed numeric | Added tokens / query |
|---|---:|---:|---:|---:|---:|---:|
| bare | 0 | 0 | 0 | 0 | **8** | 0 |
| **bare_format** | **24** | 24 | **8** | 4 | **8** | **44** |
| v1 | 8 | 8 | 4 | 1 | 7 | 198 |
| **v2** | 22 | 22 | **8** | 5 | **8** | 312 |

Retrieval loss per condition — the oracle run against the frozen run, paired on the question (paper, table and query labels; the page is excluded because the oracle moves it):

| Condition | Frozen exact | Oracle exact | Mean difference | 95% CI | Fixed | Regressed |
|---|---:|---:|---:|---|---:|---:|
| bare | 0 | 0 | +0.000 | [+0.000, +0.000] | 0 | 0 |
| bare_format | 4 | **8** | **+0.133** | [+0.032, +0.259] | 4 | 0 |
| v1 | 3 | 4 | +0.033 | [+0.000, +0.103] | 1 | 0 |
| v2 | 5 | **8** | +0.100 | [+0.000, +0.212] | 3 | 0 |

Contrasts within the oracle run:

| Contrast | Mean difference | 95% CI | Fixed | Regressed |
|---|---:|---|---:|---:|
| bare_format − bare | +0.267 | [+0.103, +0.448] | 8 | 0 |
| v1 − bare | +0.133 | [+0.000, +0.286] | 4 | 0 |
| v2 − bare | +0.267 | [+0.107, +0.438] | 8 | 0 |
| **v2 − bare_format** | **+0.000** | [−0.143, +0.129] | 2 | 2 |
| v1 − bare_format | −0.133 | [−0.300, +0.000] | 1 | 5 |

**What this shows.**

1. **About half the extraction error was retrieval error.** Supplying the correct page takes `bare_format` from 4 exact to 8 and v2 from 5 to 8, with nothing regressing. On the 8 repaired queries alone, `bare_format` recovers 4 and v2 recovers 3, against 0 for both before the repair. Any future version of this pipeline buys more by fixing page selection than by rewriting the instructions.
2. **The tie between one sentence and the full skill survives.** With retrieval perfect, `bare_format` and v2 both reach 8 exact; the paired difference is again exactly +0.000, and v2 costs seven times the tokens. The earlier result was not an artifact of the retrieval ceiling masking a real difference.
3. **The strongest form of the finding.** Under the formatting-relaxed check, `bare`, `bare_format` and v2 all recover **the same 8 numbers**, and v1 recovers 7. Given the right page, the instruction text does not change which number this model reads off it at all. It changes only whether that number comes back in a form a program can accept — which is what the 0 / 24 / 8 / 22 validity column measures, and nothing else.
4. **v1 is worse than one sentence, not just no better.** Against `bare_format` it loses 5 queries and recovers 1, mean −0.133. Its instructions crowd out the output contract that `BASE` already states.
5. **The remaining ceiling is the model.** Even handed a page that provably contains the answer, the best condition reads 8 of 30 cells correctly. 22 failures remain that no amount of retrieval or instruction fixes at this model size.

`oracle_lock.json` records the derived input's hash and carries the three pre-registered condition hashes forward unchanged; `oracle_manifest.json` lists the frozen and oracle page of every query and the repair status of each. `v2_workflow_only` is not run here: it produces 2 valid responses and 0 exact on the frozen split, so there is no extraction accuracy for an oracle page to improve.

## Post-hoc model size: the same queries on Qwen2.5-7B

Added 2026-12-17, after the report's first version, and reported as post-hoc. **Why:** the 3B results leave open whether the workflow text is useless or the model is too weak to use it. **What changed:** only the checkpoint, `mlx-community/Qwen2.5-7B-Instruct-4bit` at revision `c26a38f6a37d0a51b4e9a1eb3026530fa35d9fed`. The frozen held-out input was rebuilt with `restore_frozen.py` and passed the lock's hash check; the three pre-registered instruction hashes also passed; decoding, budget, batch size and scorer are unchanged. `evaluate.py` gained `--hf-model` and `--revision` for this (defaults keep the 3B), and `summary.json` now records the checkpoint actually used. Run on an Apple M5 with 16 GB, Python 3.14.7, MLX 0.32.5, MLX-LM 0.32.2. The local 3B weights were deleted before this run to free space; the 3B results above are the stored responses, not a rerun.

| Condition | 3B valid | 3B strict exact | 3B relaxed | 7B valid | 7B strict exact | 7B relaxed |
|---|---:|---:|---:|---:|---:|---:|
| Bare | 0 | 0 | 5 | 14 | 1 | 5 |
| Format only | 22 | 4 | 4 | 30 | 5 | 5 |
| Workflow only | 2 | 0 | 4 | 21 | 5 | 7 |
| Skill v1 | 7 | 3 | 4 | 24 | **9** | **11** |
| Skill v2 | 21 | 5 | 5 | 27 | 4 | 4 |

Paired, paper-clustered bootstrap (12,000 resamples, seed 29), 7B, in percentage points:

| Contrast | Strict exact | Relaxed numeric |
|---|---|---|
| Skill v1 − Bare | +26.7 [+10.0, +46.7] | +20.0 [+6.5, +36.7] |
| Skill v1 − Format only | +13.3 [−3.3, +32.1] | +20.0 [+6.2, +37.9] |
| Skill v2 − Format only | −3.3 [−23.3, +15.6] | −3.3 [−23.3, +15.4] |
| Workflow only − Format only | +0.0 [−22.6, +23.1] | +6.7 [−10.3, +26.7] |
| Skill v2 − Skill v1 | −16.7 [−29.0, −6.2] | −23.3 [−40.0, −7.7] |

**What this shows.** The larger model needs less help with format: Bare is already valid on 14/30, and Format only reaches 30/30. Unlike on 3B, Skill v1's extraction workflow now finds more correct numbers, 11 against 5. Skill v2 does not: its revision was made from the 3B model's development failures, and on 7B it loses every one of five strict matches it differs on from v1. The workflow-only control (7 relaxed against 5) points the same way as v1 but its interval spans zero. **Limits:** post-hoc, one greedy run per condition, 30 queries, five conditions and many contrasts without correction; the no-page contamination probe and the extension and oracle splits were not rerun on 7B.

## Scoring

- **Valid**: raw JSON with the two required keys and types, a numeric string with line IDs that exist in the excerpt, or the allowed abstention.
- **Strict exact**: valid, and the normalised decimal equals the annotated value. Trailing zeros and thousands separators are equivalent; percentage scales are preserved.
- **Exact with evidence**: strict exact, and a cited line contains that number. This can still pass when a duplicate of the number sits in the wrong cell.
- **Relaxed numeric**: a symmetric diagnostic applied to every condition that tolerates a Markdown fence and a trailing footnote mark and ignores the evidence field. It isolates "did it read the right number" from "did it obey the output contract".
- Uncertainty: paper-clustered percentile bootstrap, 12,000 resamples, seed 29, on paired differences.

`analysis.py` recomputes every reported number here from the stored responses, so no reported figure depends on a person reading an output. The brief also asks for task success on a **blinded rubric**, which no script can supply: `blind_rating/` holds the rubric, the blinded sheets and the agreement scorer for that, and it is the only part of the study where a person scores a model response. Result: a three-author group review of 60 responses (20 probes x 3 conditions) in `blind_rating/group_review/`; full success 7/20 bare, 7/20 v1, 4/20 v2; no independent ratings, so no agreement coefficient.

## Files

| File | Purpose |
|---|---|
| `build_corpus.py` | Builds the frozen corpus from the pinned MetaLead release: fetches PDFs, selects the candidate page, writes the manifest |
| `corpus_utils.py` | Page selection, excerpt construction, line numbering, number normalisation |
| `evaluate.py` | Runs the three conditions at the matched budget and writes one record per query |
| `analysis.py` | Scores stored responses and writes the summary tables |
| `restore_frozen.py` | Re-fetches the evaluated PDFs by digest and rebuilds the frozen inputs |
| `skill/v1`, `skill/v2` | The two skill folders under test |
| `results/` | Every model response, per condition and split, plus the scored summaries |
| `DEV_REVISION.md` | The development failures that motivated v2, written before the held-out run |
| `ablation_conditions.json` | The post-hoc conditions: their instruction text, hashes, and the frozen inputs they reuse |
| `build_extension.py` | Rebuilds the papers dropped for a fetch failure and freezes them as a separate split |
| `memory_probe.py` | Post-hoc contamination check: the same queries with no excerpt supplied |
| `build_oracle.py` | Rebuilds the held-out probes with oracle retrieval, so every excerpt contains the reference value |
| `oracle_delta.py` | Pairs the frozen run against the oracle run per condition to isolate retrieval loss |
| `agent_loading/` | Measures the Agent Skills loading mechanism in a real host, which the main harness cannot do |
| `model_size_analysis.py` | Post-hoc 3B/7B comparison: counts and strict/relaxed paired contrasts |
| `results/heldout_7b/` | The 7B responses for all five conditions |
| `blind_rating/` | Materials for the blinded human rubric the brief asks for; a script cannot produce it |
| `ablations/v2_workflow_only/SKILL.md` | Skill v2 with its output-contract step and worked example removed |

## Run it

Replay the scores from the stored responses — no inference, no network:

```bash
cd experiment && python3 analysis.py --runs results/heldout --out replay_analysis.json && cmp replay_analysis.json results/heldout_analysis.json
```

Fresh inference needs Apple Silicon and Python 3.13:

```bash
cd experiment && python3 -m pip install -r requirements.txt
```

```bash
cd experiment && python3 restore_frozen.py --manifest source_manifest.json --lock locked_conditions.json --out replay_corpus
```

```bash
cd experiment && python3 evaluate.py --corpus replay_corpus --out new_holdout --split test --conditions bare v1 v2 --lock locked_conditions.json && python3 analysis.py --runs new_holdout --out new_analysis.json
```

Check the skill's own validator against its worked example:

```bash
cd experiment && python3 skill/v2/paper-to-matrix/scripts/check_answer.py skill/v2/paper-to-matrix/examples/example.json
```

Reproduce the post-hoc ablation and its contrasts:

```bash
cd experiment && python3 evaluate.py --corpus replay_corpus --out new_ablation --split test --conditions bare_format --lock locked_conditions.json --ablation
```

```bash
cd experiment && python3 evaluate.py --corpus replay_corpus --out new_workflow --split test --conditions v2_workflow_only --lock locked_conditions.json --ablation
```

```bash
cd experiment && python3 analysis.py --runs results/heldout results/ablation_format results/ablation_workflow --conditions bare bare_format v2_workflow_only v1 v2 --out replay_factorial.json && cmp replay_factorial.json results/factorial_analysis.json
```

Rebuild and score the extension split:

```bash
cd experiment && python3 build_extension.py --out extension_corpus && python3 evaluate.py --corpus extension_corpus --out new_extension --split test --conditions bare bare_format v2_workflow_only v1 v2 --lock extension_corpus/extension_lock.json --ablation
```

```bash
cd experiment && python3 analysis.py --runs results/extension --conditions bare bare_format v2_workflow_only v1 v2 --out replay_extension.json && cmp replay_extension.json results/extension_analysis.json
```

Rebuild and score the oracle-retrieval split:

```bash
cd experiment && python3 build_oracle.py --corpus replay_corpus --lock locked_conditions.json --out oracle_corpus
```

```bash
cd experiment && python3 evaluate.py --corpus oracle_corpus --out new_oracle --split test --conditions bare bare_format v1 v2 --lock oracle_corpus/oracle_lock.json --ablation
```

```bash
cd experiment && python3 analysis.py --runs results/oracle --conditions bare bare_format v1 v2 --out replay_oracle.json && cmp replay_oracle.json results/oracle_analysis.json
```

```bash
cd experiment && python3 oracle_delta.py --frozen results/heldout results/ablation_format --oracle results/oracle --conditions bare bare_format v1 v2 --out replay_oracle_delta.json && cmp replay_oracle_delta.json results/oracle_delta.json
```

Reproduce the contamination probe:

```bash
cd experiment && python3 memory_probe.py --corpus replay_corpus --split test --out new_nopage
```

Rerun the 7B comparison (downloads about 4.3 GB) and score it against the stored 3B responses:

```bash
cd experiment && python3 evaluate.py --corpus replay_corpus --out new_7b --split test --conditions bare bare_format v2_workflow_only v1 v2 --lock locked_conditions.json --ablation --hf-model mlx-community/Qwen2.5-7B-Instruct-4bit --revision c26a38f6a37d0a51b4e9a1eb3026530fa35d9fed
```

```bash
cd experiment && python3 model_size_analysis.py --out replay_model_size.json && cmp replay_model_size.json results/model_size_analysis.json
```

## Known weaknesses of this design

1. **The bare baseline fails on format, not on extraction — now measured.** All 30 bare responses were judged invalid, but 10 of them parse as JSON and the relaxed check recovers 5 correct numbers; the usual causes are a Markdown code fence and copied line text in the `lines` array instead of bare line IDs. The `bare_format` ablation above confirms this directly: one formatting sentence reaches 22 valid responses, so the headline 0 → 21 validity gain is attributable to output-contract compliance rather than to the skill's extraction workflow.
2. **The skill is injected, not loaded — now measured in a host that loads it.** `SKILL.md` is appended to the system prompt on every call, so in the main table the `description` field does nothing, `WHEN_TO_USE.md`, `examples/` and `scripts/check_answer.py` are never opened, and the reported +312 tokens per query is an *injection* cost rather than the "token cost at load" the brief asks for. `agent_loading/` runs the same skill folder in the Claude Code CLI over 10 matched probes and 10 controls: the skill loads on **10/10** matched and **0/10** controls, including five near-misses on the identical `page.txt`, so the trigger is real; the cost at load is **48 tokens per task plus 307 only when it matches**, about a quarter of the reported figure on a one-in-ten workload; and `check_answer.py` runs **0 times in 20 tasks**, because `SKILL.md` never tells the agent to use it. The same directory also carries the brief's bonus condition: all three conditions run in that second agent over the full held-out split, where the main finding replicates — the bare agent names the correct number on 22 of 22 answerable probes and is strictly valid 0 times out of 30, v1 loads on every probe and is also strictly valid 0 times, and only v2 is ever strictly valid, 10 times out of 30. The main table still measures the instruction text, not the mechanism, and the two are reported separately.
3. **Contamination was tested and not found, for this model.** The no-page probe scores 0 of 30, so nothing in the main table is attributable to recall. This result is about a 3B model; a larger model would need the probe re-run before the same claim could be made.
4. **Page selection bounds every condition — now measured.** The reference value appears somewhere in only 22 of the 30 supplied pages, so 8 queries were unanswerable from what the model was given. The oracle-retrieval ablation above repairs all 8 and recovers 4 of them for `bare_format` and 3 for v2, so roughly half of the observed extraction error was really retrieval error. Page selection remains the single largest tractable source of loss in this pipeline.
5. **Two model sizes, one decoding configuration.** The 7B rerun (post-hoc) shows that the main conclusion depends on the model, so the 3B result should not be read as a general property of the skill. Decoding is greedy and each query is generated once, so no run-to-run variance is measured. The pre-registered comparison is 30 queries and its intervals are wide; the extension split adds 22 more, scored separately, and agrees.
6. **The oracle retriever is an upper bound, not a usable component.** It is allowed to see the reference value when choosing the page, so its scores say what the pipeline could reach with perfect retrieval, not what any deployable retriever would reach. It also cannot rescue a value that is absent from the extracted text — here that set happened to be empty, which may not hold on another corpus.
7. **Nothing is measured beyond strict page-level retrieval.** Multi-page tables, figures and appendices are out of scope; a query whose answer spans two pages would fail under the oracle too.
