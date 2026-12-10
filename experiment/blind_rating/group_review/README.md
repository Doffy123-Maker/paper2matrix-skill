# Three-member human blind evaluation and review

The three-member project group completed human blind evaluation and item-by-item review of 60 responses, establishing the final rubric scores and reasons. The responses cover 20 sampled held-out probes under three conditions, not 60 distinct probes.

## Method

All three group members participated in the human evaluation and reviewed the responses item by item using the project rubric and blind-evaluation materials. The final scores are the group's human review conclusions. The available record is a final group score table, not three separately completed individual score sheets; no human inter-rater agreement coefficient is reported. This record does not establish independent individual ratings or verify condition concealment throughout the human review.

The task-success rubric follows `../RATING_GUIDE.md`: correct answers and justified refusals receive 2; partial successes receive 1; failures receive 0. Empty or truncated responses receive 0. Machine readability and unsupported evidence are separate binary columns.

## Results

| Condition | Responses | Success 0 / 1 / 2 | Full success | Full success on answerable probes | Machine readable | Unsupported evidence |
|---|---:|---:|---:|---:|---:|---:|
| Bare | 20 | 9 / 4 / 7 | 7/20 (35%) | 6/15 (40%) | 6/20 | 16/20 |
| Skill v1 | 20 | 9 / 4 / 7 | 7/20 (35%) | 6/15 (40%) | 9/20 | 17/20 |
| Skill v2 | 20 | 12 / 4 / 4 | 4/20 (20%) | 4/15 (26.7%) | 17/20 | 18/20 |

These are descriptive counts on the sampled subset. They do not replace the original 30-probe deterministic results or establish a causal accuracy difference. All three conditions have four partial successes. Higher rubric-rated machine readability for v2 does not coincide with higher full task success on this subset. Rubric-rated machine readability differs from the deterministic validator's stricter schema/evidence checks.

## Files and replay

- `group_reviewed.csv`: final human-reviewed scores and Chinese reasons.
- `review_confirmation.json`: the three-member group's reported completion of item-by-item human review.
- `summary.json`: condition-level descriptive counts calculated from the final score table.
- `summarize.py`: reproduces those counts using the repository's condition key.

From the repository root, run:

```bash
python3 experiment/blind_rating/group_review/summarize.py
```

The original blank individual forms remain unchanged. No individual human scores or agreement coefficient are inferred from the final group table.
