# blind_rating/

The one thing brief A9 asks for that no amount of inference can supply: **task success on a
blinded rubric**.

Every number in the main table comes from a deterministic scorer, and a scorer can only ask
whether a response matches the reference *in the required format*. The project's central claim is
that the skill buys format compliance and not accuracy. A human rubric that also scored format
would just restate the scorer; this one judges **content only and ignores format entirely**, so it
can confirm the claim from outside the scorer — or contradict it.

## Design

| | |
|---|---|
| Items | 20 held-out probes x 3 conditions (`bare`, `v1`, `v2`) = **60 responses** |
| Raters | 3, each rating **all 60**, so agreement is computed on full overlap |
| Blinding | condition labels replaced by opaque item ids; `key.json` holds the mapping and raters do not open it |
| Randomisation | the 20 probes are sampled with seed 5051; **each rater gets an independent shuffle**, the three responses to one probe are never adjacent in anyone's order, and **each item carries its own copy of the page excerpt** so nothing reveals which items belong together |
| Calibration | 10 items from the **development** split, scored together and discussed first, so calibration cannot contaminate the rated items |
| Scale | 0 / 1 / 2 on task success, where a **correct refusal scores 2** — the reference value is absent from the supplied page on 8 of the 30 probes, so refusing is the right answer there |
| Separate columns | `machine_readable` and `unsupported` evidence, recorded per item and **not** part of the success score |
| Agreement | Krippendorff's alpha, ordinal, gate **0.667** — the figure the proposal committed to |
| Adjudication | majority; items where all three differ are reported unresolved and settled together |

`score_ratings.py` computes alpha from the coincidence matrix directly, so this directory needs
nothing outside the standard library. `--self-test` reproduces Krippendorff's worked example at
0.8154, which is what the `krippendorff` package returns on the same matrix.

## Why the reference value is visible but the condition is not

Raters see the correct answer for each item. Re-deriving it from the PDF would cost hours and add
noise, and the comparison being blinded is **between conditions**, not against the reference.

The honest limit, which belongs in the report: the conditions have different house styles — `v2`
tends to emit bare JSON, `bare` tends to write paragraphs — so a rater may sometimes infer the
condition. Instructing raters to ignore format is the mitigation, not a cure. This is the usual
situation in NLP human evaluation when systems differ in surface form.

## Procedure

Full instructions for the raters are in [RATING_GUIDE.md](RATING_GUIDE.md), including the edge
cases decided in advance (wrong scale, trailing zeros, citing every line, empty responses).

1. Regenerate the sheets, or use the ones committed here:

```
cd experiment/blind_rating && python3 make_sheets.py --heldout ../results/heldout --dev ../results/dev_initial ../results/dev_revision --corpus ../replay_corpus --out sheets
```

2. The three raters do the calibration round together, then fill `sheets/rater_A.csv`,
   `rater_B.csv`, `rater_C.csv` independently.
3. Score:

```
cd experiment/blind_rating && python3 score_ratings.py --sheets sheets --out results/rating_analysis.json
```

The output reports alpha against the gate, any item missing a rating, any item with no majority,
and per condition the distribution of 0/1/2, the mean score and the full-success rate — with the
automatic scorer's `valid` and `exact` counts beside them for comparison.

## Why a correct refusal scores 2

On 8 of the 30 held-out probes the page selector supplied a page that does not contain the
reference value at all — the oracle-retrieval ablation repairs exactly those. A response that
refuses on one of them is right, and a scorer that marks it wrong is measuring the retriever, not
the model. The rubric therefore scores a justified refusal as full success, and `score_ratings.py`
additionally reports success restricted to the probes that are answerable at all.

## Status

Sheets, guide and scorer are ready; the pipeline was dry-run end to end on synthetic ratings
outside the repository, and no synthetic rating is stored here.

The three authors reviewed all 60 responses together and recorded one **final group score per item**
in [group_review/](group_review/README.md). What exists is that group table, **not three independently
completed sheets**: `sheets/rater_A|B|C.csv` stay blank, so **no inter-rater alpha is reported** and the
record cannot show that condition labels stayed hidden throughout the review. The 60 responses are 20
sampled probes under three conditions. Descriptive counts only; they do not replace the 30-probe
deterministic results.

| Item | Result |
|---|---|
| Items (responses) | 60 = 20 probes x 3 conditions |
| Ordinal Krippendorff's alpha (gate 0.667) | not computed: no independent ratings |
| Full success (score 2), bare / v1 / v2 | 7/20 / 7/20 / 4/20 |
| Full success on answerable probes, bare / v1 / v2 | 6/15 / 6/15 / 4/15 |
| Machine readable (rubric), bare / v1 / v2 | 6/20 / 9/20 / 17/20 |
| Unsupported evidence, bare / v1 / v2 | 16/20 / 17/20 / 18/20 |

Reading: v2 is the most machine readable and the least often fully correct on this subset, which
fits the main finding that the skill buys parseable output rather than accuracy; with n = 20 per
condition that is a pattern, not a test. Replay: `python3 experiment/blind_rating/group_review/summarize.py`.

This directory was briefly built twice, by two sessions at once. The duplicate rubric document,
the stray top-level `key.json` and the stray top-level `pages/` from the other attempt are removed;
its two substantive ideas — scoring a justified refusal as full success, and recording unsupported
evidence in its own column — are merged into the rubric above.

## Files

| File | Purpose |
|---|---|
| `make_sheets.py` | Samples probes, blinds and shuffles per rater, writes the sheets and `key.json` |
| `score_ratings.py` | Un-blinds, adjudicates, computes ordinal Krippendorff alpha, writes the table |
| `RATING_GUIDE.md` | What the raters read before starting: the scale, the three columns and the edge cases decided in advance |
| `sheets/rater_?_items.md` | One rater's 60 items in that rater's own order |
| `sheets/rater_?.csv` | That rater's answer sheet: `success_0_1_2`, `machine_readable_0_1`, `unsupported_0_1`, `note` |
| `sheets/calibration_items.md` | The 10 development items for the calibration round |
| `sheets/pages/` | One copy of the page excerpt per item, named by item id |
| `sheets/key.json` | Item id to condition. **Raters must not open this.** |
