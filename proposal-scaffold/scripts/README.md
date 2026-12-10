# scripts/

## `collect_arxiv.py` — paper selection (W1 step ②)

Applies the rules in `data/README.md` in three stages. Parameters (categories, main-text page range, whole-PDF cap `max_total_pages`, counts, `split_seed`) come from the `data:` section of `config.yaml`; the date window (2026-01-01 to 2026-11-15) is a script constant matching the data card.

```bash
# 1. enumerate every eligible paper's metadata (expect 1–2 h: the test run saw ~9 s per API request)
.venv/bin/python scripts/collect_arxiv.py pool

# 2. walk the shuffled pool, download PDFs, check main-text and whole-PDF length and the results-table heuristic
.venv/bin/python scripts/collect_arxiv.py screen

# 3. people fill `human_confirmed` (and `main_pages` for rows flagged references_heading_not_found)
#    in data/raw/candidates.csv (see data/README.md, section 6)

# 4. preview, then write the split (refuses to overwrite an existing one)
.venv/bin/python scripts/collect_arxiv.py freeze
.venv/bin/python scripts/collect_arxiv.py freeze --freeze
```

Outputs of stages 1–2 go to `data/raw/` (git-ignored): `pool.jsonl`, `pdfs/`, `candidates.csv`. Stage 4 writes the committed files in `data/splits/`: `dev.json`, `heldout.json`, `pool_ids.txt`, `screening_log.csv`.

### Options

| Stage | Option | Default | Meaning |
|---|---|---|---|
| all | `--out-dir DIR` | `data/raw` | Where pool, PDFs and candidates live. Use a scratch directory for tests |
| `pool` | `--date-from`, `--date-to` | 2026-01-01, 2026-11-15 | First-version submission window |
| `pool` | `--chunk-days N` | 7 | Days covered by one API query; small windows keep result offsets low, which the arXiv API handles more reliably |
| `pool` | `--page-size N` | 200 | Results per API page |
| `pool` | `--limit-per-query N` | none | **Tests only.** Caps results per query, so the pool is a biased subset |
| `screen` | `--target N` | `n_papers` + `--buffer` | Stop after N papers pass the automatic checks |
| `screen` | `--buffer N` | 15 | Extra candidates beyond 40 to cover papers people reject |
| `screen` | `--max-downloads N` | none | **Tests only.** Stop when the walk needs an (N+1)-th new download; PDFs already in `pdfs/` do not count |
| `freeze` | `--freeze` | off | Without it, `freeze` only prints what it would write |

`screen` can be re-run: rows already in `candidates.csv` (including people's confirmations) are kept and the walk continues from where it stopped, so raising `--target` later does not change earlier decisions.

All requests to arXiv (API pages and PDF downloads) are spaced at least 3 s apart, as arXiv's API terms ask. Downloads send a generic User-Agent with no personal details.
