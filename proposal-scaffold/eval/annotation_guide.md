# Gold annotation guide

How to write one gold matrix entry (`data/gold/<paper_id>.json`, format `eval/schema.json`). Two people annotate the same pilot papers independently; `eval/agreement.py` compares them. Do not look at the other person's file or at any model output before you submit.

## Workflow

1. Open the PDF itself (not a summary, not a model output).
2. Find the **main results table**: the table the paper presents as its main comparison, usually the first results table in the experiments section. If unclear, take the first table that compares the proposed method with baselines.
3. Write one row per (dataset, metric) column or row of that table where the proposed method has a number. Other tables (ablations, analysis) are not annotated.
4. Fill `task` and `limitations`, then validate the file: `.venv/bin/python -c "import json,jsonschema;jsonschema.validate(json.load(open('data/gold/ID.json')),json.load(open('eval/schema.json')))"`.
5. Note the minutes spent in `data/gold/annotation_log.csv` (paper_id, annotator, minutes, unsure_notes).

## Fields

**task**: one sentence naming the problem the paper addresses, not the method and not the dataset. "Open-vocabulary object detection in aerial images", not "We propose AeroDet".

**dataset**: the dataset name exactly as the paper writes it, plus the split if the table states one (`COCO val2017`). Use the paper's name, not a description ("an NLI benchmark") and not your own abbreviation.

**metric**: the metric name with its variant or unit as the table header gives it (`Top-1 Acc. (%)`, `BLEU`, `F1 (macro)`). If the header only says "Acc.", write "Acc.".

**baseline**: the **strongest** baseline on that dataset and metric in the main results table, meaning the non-proposed method with the best number in that column (higher or lower is better as the paper states). Exclude: the proposed method, its own variants and ablations, and "Oracle" / "Upper bound" / human rows. If two baselines tie, take the one listed first. Write its name as the table writes it.

**value**: the proposed method's number, **copied character for character as printed** (`71.3`, not `71.30` or `0.713`). Drop a `±` part and anything after it; keep a `%` only if it is printed in the cell. If the paper reports several variants of the proposed method, take the one the paper marks as its main or final model (often bold or "Ours"); if none is marked, the last "Ours" row.

**evidence**: a verbatim span of the paper containing the value, normally the table row copied as text. Copy from the PDF; do not retype.

**limitations**: limitations **the authors state** about their own work, one item each, paraphrased in one sentence. Sources: a Limitations section, a "limitations" paragraph in the conclusion, or explicit statements such as "our method does not handle ...". Not limitations: future-work wishes without a stated shortcoming, your own criticism, ethics boilerplate that is not about this method. If the paper states none, write `["not stated"]`.

## How your annotation is checked

- **Which rows you write down matters as much as what you put in them.** Gold passes only if the two annotators reach pooled α ≥ 0.667 on baselines and values of shared rows **and** row-level F1 ≥ 0.8 on which rows they listed. α alone cannot see rows only one person wrote, so follow workflow step 3 exactly: every (dataset, metric) cell of the main results table where the proposed method has a number, nothing from other tables.
- **Names**: the scorer tolerates spacing and punctuation differences (`COCO val2017` = `COCO val 2017`) but not different benchmarks (`ImageNet` ≠ `ImageNet-A`). Still copy names as the paper writes them; the tolerance is a safety net, not a licence to paraphrase.
- **Task and limitations** are scored by word overlap and reported separately from the headline score, but they are still checked: write them carefully.

## Unclear cases

- Write your best answer **and** record the doubt in `annotation_log.csv` (`unsure_notes`). Do not leave a field empty.
- Do not resolve a doubt by asking the other annotator before both files are submitted; α must be computed on independent work.
- After the pilot, the two annotators discuss every disagreement and the decision becomes a rule in this guide (add it under "Decisions" below with the date). The held-out gold is annotated with the updated guide.

## Decisions

| Date | Case | Rule |
|---|---|---|
| | | |
