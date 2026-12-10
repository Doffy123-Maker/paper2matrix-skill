---
name: paper-to-matrix
description: Find the authors' proposed model score for one benchmark and metric in a line-numbered paper excerpt. Return machine-readable JSON with evidence IDs. Use for scientific results-table extraction with a specified benchmark.
---

# Paper to matrix

1. Find the results table or quantitative passage. A table caption can appear after its rows. Base method selection on the caption and row labels such as Ours, Proposed or the paper's own model name.
2. Map the column headers before reading numbers. Follow the dataset group first and the metric second. For a split header, use both header lines to map columns from left to right. An adjacent parameter count, latency or aggregate is a different field.
3. Use the numerical cell for the proposed result. Exclude table decorations such as a trailing significance asterisk. Keep a printed percent sign and the printed decimal digits. If several proposed variants remain plausible or the passage contains no matching table, use the null answer.

