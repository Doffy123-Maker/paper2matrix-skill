# Data card: paper selection

This file fixes which papers enter the study and why, before any experiment is run. Every rule below is applied by `scripts/collect_arxiv.py`, so the selection can be re-run and checked.

## 1. Source

**arXiv, via the official arXiv API.**

| Why arXiv | What it gives the study |
|---|---|
| Open access, free, no account needed | Anyone can re-download the same inputs |
| Stable IDs with explicit versions (e.g. `2611.01234v1`) | The frozen split points to exact documents; a later revision cannot change our inputs |
| Machine-readable metadata (category, submission date) | Selection rules can be applied by a script rather than by hand |

**Redistribution.** arXiv's default license does not let us re-host papers. The repository therefore stores only arXiv IDs, versions and SHA-256 hashes of the PDFs (`data/splits/`); PDFs are downloaded locally into `data/raw/`, which is git-ignored.

## 2. Inclusion rules

A paper is eligible if **all** of the following hold:

| Rule | Value | Why |
|---|---|---|
| Primary category | `cs.CL` or `cs.CV` | Empirical ML papers report task, dataset, baseline and metric, which is exactly what the matrix schema (`eval/schema.json`) asks for. Two neighbouring subfields add variety without changing the kind of paper. |
| First version submitted | 2026-01-01 to 2026-11-15 | Recent papers are less likely to be in the model's training data, so the agent has to read the paper rather than recall it. We record the model's stated training cutoff in the report and note how many papers fall after it. |
| Main-text length | 8–12 pages, from page 1 to the page where the References heading appears (that page included) | This is how venues count a paper's length (ACL, CVPR and NeurIPS limits exclude references and appendices), so the rule keeps normal conference papers that carry an appendix. Under the earlier whole-PDF reading only about 1 in 4 downloaded papers qualified and nearly every paper with an appendix was excluded (decided 2026-11-18). |
| Whole PDF length | at most 30 pages | The harness sends the full extracted text, references and appendix included, so this cap bounds tokens and cost per paper. |
| Contains a quantitative results table | at least one table with numeric results comparing the proposed method to a baseline | The main grounding metric checks reported numbers against the source text; a paper without such a table has nothing to check. |
| Language | English | Matches the schema, rubric and raters. |

**Excluded:** surveys, position papers, purely theoretical papers, dataset-only papers with no method comparison, and withdrawn papers.

## 3. Sampling and split

1. The script builds the candidate pool from the rules above.
2. It shuffles the pool with a fixed seed (`data.split_seed` in `config.yaml`) and walks down the shuffled list, keeping the first 40 papers that pass the table check (automatic heuristic, then confirmed by a person). Taking papers in random order, rather than picking them, keeps our own taste out of the sample.
3. The first 10 kept papers form the **dev** split and the next 30 the **held-out** split.
4. Both splits are frozen on **2026-11-20** in `data/splits/dev.json` and `data/splits/heldout.json`, with arXiv ID, version, title, primary category, main-text and whole-PDF page counts, and PDF SHA-256.

**Dev** papers are used for writing the skill, its two worked examples and the failure analysis. **Held-out** papers are not opened by anyone writing the skill; the harness loader exposes dev IDs only.

## 4. Optional out-of-domain stress set (not part of the main result)

If W2 is on schedule, about 10 extra papers from quantitative empirical fields outside CS (e.g. medRxiv, arXiv `econ` / `q-fin`) are added, selected with the same length, date and results-table rules. They are used only for the failure analysis and the "when not to use it" section of the skill, because the schema was designed for empirical ML papers and a lower score there could reflect schema mismatch rather than the skill. Pure mathematics papers are excluded: they have no datasets or baselines to extract.

## 5. Known biases

- Only two CS subfields; results may not hold for other fields (see section 4).
- The 8–12 main-text pages rule drops short papers (e.g. 4–6 page workshop or short-track papers) and long journal-style papers; the 30-page cap drops papers with very long appendices. Results may not hold for those formats.
- The results table may sit in the appendix: the table heuristic reads the whole PDF, and the person confirming each paper checks that a main result is reported.
- English only.
- One annotation team; gold matrices reflect our reading of each paper. Agreement between raters is reported as Krippendorff's α.

## 6. How the rules are implemented

`scripts/collect_arxiv.py` (usage in `scripts/README.md`). Every paper the walk touches gets a row in `candidates.csv` with the reason it was kept or dropped; at freeze time that file is copied to `data/splits/screening_log.csv`, so every exclusion can be audited.

**Pool.** One arXiv API query per category per 7-day window (`cat:cs.CL AND submittedDate:[...]`). `cat:` also matches cross-listed papers, so results whose *primary* category is not cs.CL / cs.CV are dropped, as are results whose first-version date (`published`) falls outside the window. The sorted list of pool IDs and its SHA-256 are saved at freeze time, so the shuffle can be reproduced even if arXiv's index changes later.

**Order.** Pool IDs are sorted, then shuffled with `random.Random(split_seed).shuffle`. Papers are examined strictly in that order.

**Checks, in order** (the first failing check is recorded in `auto_status`):

| Check | Source | Rule | Excluded as |
|---|---|---|---|
| Withdrawn | metadata | "withdrawn" in the comment or start of the abstract | `excluded:withdrawn` |
| Paper type | title | survey, systematic / literature / scoping review, "a review of", position paper or "Position:", tutorial, "overview of", primer | `excluded:title_keyword` |
| Length pre-filter | arXiv comment | authors state more than 30 pages | `excluded:comment_pages` |
| Whole-PDF length | downloaded PDF | more than 30 pages counted by pypdf | `excluded:total_pages` |
| Main-text length | PDF text | references heading found on a page outside 8–12, or no heading and the whole PDF is under 8 pages | `excluded:main_pages` |
| Results table | PDF text | see below | `excluded:no_results_table` |

**Comment pre-filter.** It only skips downloads that cannot pass. A stated page count describes some of the PDF's pages, so the whole PDF is at least that long; a stated count above 30 therefore fails the whole-PDF cap. It is no longer compared with the 8–12 limit: authors write "8 pages + appendix", "25 pages" or the total inconsistently, so a stated count says nothing reliable about main-text length. A missing or small stated count never admits a paper.

**Where the main text ends.** pypdf extracts each page's text; the references section starts on the first page, from page 3 on, that has a line consisting only of "References" or "Bibliography" (any case), optionally numbered ("7 References", "VII. REFERENCES"). Main-text pages = that page number, since that page still holds main text above the heading. Pages 1–2 are skipped because a heading there is a table of contents or a running header, and a whole-line match avoids sentences that mention "references". The page is stored as `references_page` and `main_pages`.

**No heading found.** The paper is not guessed at and not silently dropped. If the whole PDF is under 8 pages it is excluded (main text cannot be longer than the PDF); otherwise it stays a candidate with the flag `references_heading_not_found`, and the person confirming it counts the main-text pages and writes them in `main_pages`. `freeze` refuses any `yes` row whose `main_pages` is empty or outside 8–12. Keeping these papers avoids a bias against unusual layouts (e.g. references without a heading); excluding them silently would hide that bias.

**Results-table heuristic.** The PDF text is extracted with pypdf. A paper passes if it has at least one line beginning "Table N:" / "Table N." (a caption) and at least 3 lines within 40 lines of a caption that each contain 3 or more numbers, one of them with a decimal point. This catches typical results tables (rows of scores such as `45.3 67.1 80.2`) and rejects papers whose only tables are textual (examples, prompts, hyper-parameter names). The counts are stored (`table_captions`, `dense_lines_near_tables`) so the threshold can be reviewed.

**Flags for people, not automatic exclusions.** Some rules cannot be checked reliably by text matching. These papers stay candidates and get an `auto_flags` entry for the person confirming them:
- `title_mentions_dataset_or_theory`: may be a dataset-only or theory paper.
- `abstract_suggests_survey_position_or_theory`: "we argue", "we review", "we prove", etc.
- `possibly_not_english`: under 90% of letters on the first two pages are ASCII.
- `references_heading_not_found`: main-text length must be counted by hand (see above).

**Human confirmation.** For each `candidate` row, a team member opens the PDF and fills `human_confirmed` (`yes` / `no`) and, for any `no`, a reason in `human_note`. The check is: there is a results table comparing the proposed method with at least one baseline, the paper is not a survey, position, theory-only or dataset-only paper, and `main_pages` is right (filled in by hand when flagged). Rows must be confirmed in walk order: `freeze` stops at the first unconfirmed candidate, so nobody can skip a paper they find inconvenient. `freeze` keeps the first 40 `yes` rows (10 dev, then 30 held-out), re-checks each PDF's SHA-256, and refuses to overwrite an existing split.

## 7. Pilot screening (2026-11-18, not the real split)

A test run on a deliberately small pool (673 papers: the first 40 results of each category per month) walked 21 papers in shuffled order and downloaded 15 PDFs.

| Outcome | Papers |
|---|---|
| Withdrawn | 1 |
| Comment states more than 12 pages | 5 |
| PDF under 8 pages | 2 (6, 7) |
| PDF 8–12 pages | **4** (8, 8, 11, 12) |
| PDF over 12 pages | 9 (13, 17, 19, 20, 29, 30, 32, 36, 45) |
| Passed the results-table check (of the 4) | 4 |

Under the **whole-PDF** reading of "8–12 pages", 4 of the 15 downloaded papers qualified and nearly every paper with an appendix was excluded. This led to the main-text rule in section 2.

**Same 15 PDFs re-checked with the main-text rule** (no new downloads; 2026-11-18):

| Paper | Whole PDF | Main text | Table check | Old rule | New rule |
|---|---|---|---|---|---|
| 2602.01118v1 | 20 | 9 | pass | no | **yes** |
| 2603.03637v1 | 7 | 7 | fail | no | no |
| 2604.03558v1 | 11 | 9 | pass | yes | **yes** |
| 2605.03315v1 | 8 | 8 | pass | yes | **yes** |
| 2605.08181v1 | 19 | 10 | pass | no | **yes** |
| 2607.04563v1 | 32 | 14 | pass | no | no |
| 2607.04645v1 | 8 | 6 | pass | yes | no (short paper) |
| 2608.05557v1 | 12 | 8 | pass | yes | **yes** |
| 2608.05699v1 | 30 | 8 | pass | no | **yes** |
| 2608.05825v2 | 45 | 29 | fail | no | no |
| 2609.06507v1 | 6 | 6 | fail | no | no |
| 2609.06619v1 | 13 | 11 | fail | no | no |
| 2610.09372v1 | 17 | 10 | pass | no | **yes** |
| 2610.09396v2 | 29 | 11 | pass | no | **yes** |
| 2611.10344v1 | 36 | 11 | pass | no | no (over 30) |

- The references heading was found in **15 of 15** PDFs, each time a single clean line ("References" / "REFERENCES"), with no false matches.
- Passing both length rules and the table check: **8 of 15** (old rule: 4 of 15). One paper that passed before now fails because its main text is only 6 pages, which is the intended change.
- The 5 papers the old comment filter skipped (stated count above 12) must now be downloaded, since only a stated count above 30 skips a download. Expect roughly twice as many downloads per walked paper, still a few hundred PDFs in total.
