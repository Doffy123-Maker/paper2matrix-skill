## Table 1. Skill iteration

| Version | 3B train | 3B test | 7B train | 7B test |
|---|---|---|---|---|
| Bare | 0/30 (0) | 0/22 (2) | 1/30 (14) | 1/22 (14) |
| Format only | 4/30 (22) | 3/22 (22) | 5/30 (30) | 4/22 (22) |
| Start (W1 + format) | 3/30 (24) | 1/22 (21) | 8/30 (26) | 3/22 (17) |
| Round 1: drop ± and marks | 4/30 (23) | 2/22 (19) | 7/30 (25) | 3/22 (16) |
| Round 2: check row and column | 5/30 (24) | 3/22 (22) | 6/30 (23) | 4/22 (20) |
| Round 3: worked example | 4/30 (25) | 1/22 (22) | 6/30 (29) | 4/22 (22) |
| Round 4: match Dev/Test | 4/30 (24) | 1/22 (20) | 7/30 (21) | 3/22 (18) |
| Round 5: line-ID rule (final) | 4/30 (25) | 3/22 (22) | 7/30 (27) | 3/22 (20) |

## Table 2. Models on the test set (22 queries)

| Model | Bare | Format only | Final skill | Format only + reasoning | Final skill + reasoning |
|---|---|---|---|---|---|
| 3B | 0/22 (2) | 3/22 (22) | 3/22 (22) | 1/22 (19) | 5/22 (22) |
| 7B | 1/22 (14) | 4/22 (22) | 3/22 (20) | 8/22 (22) | 8/22 (21) |
| Haiku | 0/22 (0) | 19/22 (22) | 20/22 (22) | — | — |
| Sonnet | 0/22 (0) | 20/22 (22) | 20/22 (22) | — | — |

Cells: strictly correct / n (valid JSON). Strictly correct = valid JSON and the right number. Haiku and Sonnet reason on their own in Claude Code, so they have no reasoning column.

## Table 2b. Models on the training set (30 queries)

| Model | Bare | Format only | Final skill | Format only + reasoning | Final skill + reasoning |
|---|---|---|---|---|---|
| 3B | 0/30 (0) | 4/30 (22) | 4/30 (25) | 6/30 (20) | 9/30 (24) |
| 7B | 1/30 (14) | 5/30 (30) | 7/30 (27) | 12/30 (28) | 9/30 (26) |
| Haiku | 0/30 (0) | 20/30 (28) | 19/30 (24) | — | — |
| Sonnet | 0/30 (0) | 22/30 (26) | 20/30 (26) | — | — |

Cells: strictly correct / n (valid JSON). Strictly correct = valid JSON and the right number. Haiku and Sonnet reason on their own in Claude Code, so they have no reasoning column.
