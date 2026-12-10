# eval/

All scores are computed by script against hand-annotated gold matrices. People write the gold; they never grade model outputs, so no score can depend on a rater knowing which condition produced an output.

## Files

| File | Purpose |
|---|---|
| `schema.json` | Format of one matrix entry (task, rows of dataset / baseline / metric / value / evidence, limitations). Shared by the prompt, the harness, the gold and the scorer |
| `score.py` | Scores model outputs against gold: field-level P/R/F1, numeric exact match, schema validity; aggregates per condition |
| `agreement.py` | Agreement between two people's independent gold annotations: Krippendorff's α plus pairwise F1; PASS only if both `eval.alpha_gate` and `eval.row_f1_gate` in `config.yaml` are met |
| `cost.py` | API cost per condition from harness traces (tokens × the prices in `config.yaml` `pricing:`) and a projection to the full held-out comparison against `budget.api_spend_cap_usd` |
| `annotation_guide.md` | How to write gold: main results table, strongest baseline, copying values, stated limitations, unclear cases |
| `tests/` | `test_eval.py` and small fixtures (2 fake papers) covering perfect, partial, fabricated-number, invalid-JSON, spacing variants in names, headline vs. secondary F1, annotator agree/disagree, and the row-F1 gate |

## How to run

```bash
# score one or more conditions; a source is a trace .jsonl from harness/run.py or a directory of <paper_id>.json outputs
.venv/bin/python eval/score.py bare=traces/claude-haiku-5-5/bare/RUN.jsonl skill_v1=traces/claude-haiku-5-5/skill_v1/RUN.jsonl \
    --gold-dir data/gold --pdf-dir data/raw/pdfs --out results/scores.json

# gold agreement for the pilot papers (one directory per annotator)
.venv/bin/python eval/agreement.py data/gold_pilot/A data/gold_pilot/B

# tests
.venv/bin/python eval/tests/test_eval.py
```

`--pdf-dir` re-extracts the text with the harness's own `pdf_to_text`, so the verbatim check runs on exactly the text the model saw; `--text-dir` takes pre-extracted `<paper_id>.txt` files instead. Without either, the numeric metrics are skipped. `score.py` also warns when a gold file fails the schema or a gold value is not found in the source text, which usually means an annotation typo.

## Metrics

### 1. Field-level precision / recall / F1 (primary)

Each matrix entry is broken into scorable items:

| Field | Items per entry | A predicted item is correct when |
|---|---|---|
| `task` | 1 | token F1 with the gold task ≥ 0.5 |
| `row` | 1 per row | the row is matched to a gold row (see matching) |
| `baseline` | 1 per row | its row is matched and the baseline name matches the gold baseline |
| `value` | 1 per row | its row is matched and the value is numerically equal to the gold value |
| `limitation` | 1 per item | it is matched one-to-one to a gold limitation with token F1 ≥ 0.5 |

Precision = correct items / predicted items; recall = correct items / gold items; F1 is their harmonic mean.

**Headline F1 = the structured items only (`row`, `baseline`, `value`)**, micro-averaged over all those items of all papers and seeds of a condition (each item weighs the same). `task` F1 and `limitation` F1 are reported separately as secondary numbers, together with an **all-fields F1** over all five item types for completeness. `score.py` also reports headline macro F1 (mean of per-paper F1), per-field P/R/F1, and the headline F1 of each seed with their standard deviation. A paper with no output for a seed counts as an empty prediction (recall 0), never as skipped.

**Why the headline excludes task and limitations.** Row, baseline and value are the result-extraction fields that AxCell and SciREX evaluate, and they are scored by exact key matching (names, numbers). Task and limitations are free text matched by a fuzzy token-overlap threshold, so they are noisier; mixing them into the headline would blur the main claim (does the skill extract results more correctly?). They stay visible as secondary numbers because completeness of those fields is still part of what a skill may improve.

**Why these metrics.** This is how document-level scientific information extraction is evaluated. SciREX (Jain et al., ACL 2020) scores extracted dataset / metric / task / method results with precision, recall and F1 against gold; AxCell (Kardas et al., EMNLP 2020) scores extracted (task, dataset, metric, value) result records from ML papers the same way. Using the same family of metrics makes our numbers interpretable to anyone who knows that work, and needs no human judgement of outputs.

### 2. Numeric exact match and ungrounded values

- **Numeric exact match** = gold rows whose matched predicted value equals the gold value **and** appears in the source text, divided by all gold rows.
- **Ungrounded value rate** = predicted values (all rows, matched or not) that appear nowhere in the source text, divided by all predicted rows. This is the fabrication signal.

A value "appears" when some number in the extracted text is numerically equal to it (`71.3` = `71.30`; `%` and anything after `±` ignored; Unicode minus normalised). A baseline's number copied into the method's row is in the text but wrong: it fails exact match but is not ungrounded. A number that exists nowhere in the paper is both.

**Why.** AxCell requires extracted result values to match exactly, because a literature matrix with a near-miss number is wrong. Checking the value against the source text separates a wrong pick (a real number from the wrong cell) from an invented one, which is the failure the proposal expected to be most common in the bare agent.

### 3. Schema validity rate

- `schema_valid`: after removing one surrounding Markdown code fence, the output parses as JSON and passes `schema.json`. Same rule as the harness's `schema_valid` trace field.
- `strict_json` (reported alongside): the raw output is a JSON object with nothing around it.

Field scoring uses the most lenient parse (fence removed, else the outermost `{...}`), and reads whatever fields exist even if the object fails the schema. So a slightly malformed output loses on validity but is not also zeroed on content; the two effects stay separate.

## Matching rules

**Name normalisation** (datasets, metrics, baselines): Unicode NFKC, lower-case, every run of non-alphanumeric characters becomes a space. `DOTA-v2` = `dota v2`; `F1 (macro)` = `f1 macro`.

**Names match** when either rule holds:
1. **Compact equality**: the names are identical after removing every space and non-alphanumeric character (`COCO val2017` = `COCO val 2017` → `cocoval2017`; `ImageNet-1K` = `ImageNet 1K`; `DOTA-v2` = `DOTAv2`).
2. **Token Jaccard strictly greater than 0.5** on the normalised token sets. The more-than-half threshold follows SciREX, which matches a predicted entity to a gold one only when they overlap by more than half.

**Why both rules.** Jaccard alone fails on spacing variants, because they split into different tokens (`COCO val2017` vs `COCO val 2017` has Jaccard 0.25) although they name the same thing. Compact equality fixes exactly that case without loosening the threshold: `ImageNet` vs `ImageNet-A` still do **not** match (compact `imagenet` ≠ `imageneta`, Jaccard 0.5 is not > 0.5), which is correct because they are different benchmarks. The annotation guide and the prompt still ask for names exactly as the paper writes them.

**Rows** are paired one-to-one between prediction and gold: a pair is a candidate when both the dataset names and the metric names match; candidates are taken greedily by summed Jaccard similarity. Dataset + metric identify a result cell in the main table, so they are the natural key; baseline and value are then scored on the paired rows only.

**Free text** (`task`, each `limitations` item) is compared with SQuAD-style token F1 (Rajpurkar et al., EMNLP 2016) on normalised tokens, threshold 0.5. Exact string match would mark every paraphrase wrong; token F1 is the standard lenient measure for short free-text answers. Limitations are paired one-to-one greedily. `["not stated"]` matches `["not stated"]`.

## Annotation agreement (`agreement.py`)

Two people annotate the same pilot papers independently. Gold is trusted only if **both** gates pass:

1. pooled Krippendorff's α ≥ `eval.alpha_gate` (0.667), and
2. pairwise row-level F1 between the two annotators ≥ `eval.row_f1_gate` (0.8).

**Why two gates.** α is computed only on rows both annotators found, so two people who agree perfectly on 2 rows but each list 5 different others would still get α = 1. Row F1 catches disagreement about which rows exist. **0.8 is our own choice, not a published standard**: we picked the same value Krippendorff uses as the "reliable" bound for α, as a simple, strict bar for a small pilot; record any change in the root README.

- **Krippendorff's α, nominal level**, on attribute units: for every row that both annotators identified (paired with the same row-matching rule as the scorer), the baseline is one unit and the value is one unit. Reported for baselines, values and pooled; the gate uses pooled.
- **Why nominal.** Each unit is a choice among unordered categories: which method is the strongest baseline, which printed number is the method's value. There is no meaningful distance between two baseline names, and a value one decimal off is simply a different number from the paper, not a "closer" agreement, so ordinal or interval distances would reward near-misses that are errors. Baseline names that the scorer would count as the same are treated as the same category.
- **Why 0.667.** Krippendorff (*Content Analysis*, 2004) recommends α ≥ 0.800 for reliable data and α ≥ 0.667 as the lowest value that allows tentative conclusions; with a small pilot we use the lower bound.
- **Pairwise F1** for the parts with no fixed set of units: which rows each person wrote down, the limitations, and the task. α needs every unit to be rated by both people, but there is no agreed list of "possible rows" (no true negatives), so agreement on what was extracted is reported as F1 between the two annotations, following Hripcsak & Rothschild (JAMIA 2005), who show that pairwise F1 is the appropriate agreement measure when negatives are undefined. Row F1 is gated (above); limitation F1 and the task match rate are reported, not gated.

## Decisions (2026-11-18)

1. **Thresholds kept**: name Jaccard > 0.5 plus the compact-equality rule; free-text token F1 ≥ 0.5. Both are fixed before any real data is seen. If the pilot gold shows a systematic problem, they may be changed only before the held-out run, with the change recorded in the root README.
2. **Headline F1 = row + baseline + value**; task, limitation and all-fields F1 are secondary (reasons above).
3. **Agreement gate = α ≥ 0.667 AND row F1 ≥ 0.8** (reasons above).

## References

- Jain, van Zuylen, Hajishirzi, Beltagy. *SciREX: A Challenge Dataset for Document-Level Information Extraction.* ACL 2020.
- Kardas, Czapla, Stenetorp, Ruder, Riedel, Taylor, Stojnic. *AxCell: Automatic Extraction of Results from Machine Learning Papers.* EMNLP 2020.
- Rajpurkar, Zhang, Lopyrev, Liang. *SQuAD: 100,000+ Questions for Machine Comprehension of Text.* EMNLP 2016.
- Krippendorff. *Content Analysis: An Introduction to Its Methodology*, 2nd ed., Sage, 2004.
- Hripcsak, Rothschild. *Agreement, the F-measure, and reliability in information retrieval.* JAMIA 12(3), 2005.

## Cost (`cost.py`)

```bash
# per-condition cost and a projection to 30 held-out papers × seeds × conditions (+ extra runs for dev iterations)
.venv/bin/python eval/cost.py bare=traces/claude-haiku-5-5/bare/RUN.jsonl skill_v1=traces/claude-haiku-5-5/skill_v1/RUN.jsonl --extra-runs 100

# second model: its own prices and its two conditions
.venv/bin/python eval/cost.py --config config.sonnet.yaml bare=traces/claude-sonnet-5-5/bare/RUN.jsonl
```

- **Per call:** uncached input × input price + output × output price; cache writes and reads use the multipliers in `config.yaml` (zero while caching is off). A call whose prompt exceeds `pricing.long_prompt_threshold_tokens` (100K) is billed entirely at the long-prompt rates, as Anthropic prices Haiku 5.5.
- **Per run** (one paper × seed): the sum over the loop's calls. Dry-run records carry no usage and are skipped and counted.
- **Projection:** each condition's mean cost per run × `n_heldout` × number of seeds, plus `--extra-runs` at the highest observed mean. A condition with no runs yet is projected at the highest observed mean, so the estimate errs high.
- **Prices** are in `config.yaml` with their source (the Anthropic model table as cached on 2026-11-03). Check them against the official pricing page before quoting a cost in the report.

**Why this exists.** The study asks what the skill costs per unit of quality, so cost is a reported metric, not just a budget check. It is also the gate for prompt caching: caching stays off (exact token accounting) unless the projection from real runs exceeds the cap. A rough estimate before any real run, assuming about 20K input tokens per call, one call for `bare` and six for a skill run, gave about $0.0035 per `bare` run, $0.024 per skill run, and about $5.5 for the whole held-out comparison plus 100 extra runs.
