# agent_loading/

**Used in the report (Section 5.3):** Claude Haiku and Sonnet, Claude Code CLI, medium effort, one run per task, conditions `bare` (no skill, no output format), `format_only` and `final` (skill folders in `../skill/`).

| Folder | Model | Split |
|---|---|---|
| `results/bonus_train_haiku/` | Haiku | iteration set, 30 queries |
| `results/bonus_train_sonnet/` | Sonnet | iteration set, 30 queries |
| `results/bonus_test_haiku/` | Haiku | test set, 22 queries |
| `results/bonus_test/` | Sonnet | test set, 22 queries |

Each folder has `runs.json` (every answer, tool call and token count), `summary.json`, and `loading_analysis.json` (scores from `score_loading.py`); `bonus_test/` also keeps its `run.log`.
