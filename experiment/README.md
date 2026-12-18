# experiment/

The study's code, skill texts, frozen inputs and every model response. The question, results, full file structure and commands are in the [repository README](../README.md).

Quick map:

- `evaluate.py` runs Qwen2.5-3B / 7B on one split for the chosen conditions (`bare`, `bare_format`, `w1_format`, `r1_format` … `r5_format`; `--reason` for reasoning mode).
- `modular/` holds the skill texts: `W1_simple.md` is the Start workflow, `R1.md` … `R5.md` are Start plus one change each; `R5.md` is the final skill.
- `results/` holds one folder per run, each with `run.log`, `summary.json` and one JSON per condition; `results/report/` holds the report tables and figures.
- `agent_loading/` holds the Claude Haiku / Sonnet runs.
- `make_report_tables.py` rebuilds every reported number from `results/`.

Files listed under "Earlier pilot material" in the repository README (`skill/v1`, `skill/v2`, `ablations/`, `blind_rating/`, the oracle files and the older `results/` folders) are not used in the report.
