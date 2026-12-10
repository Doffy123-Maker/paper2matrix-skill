---
name: paper-to-matrix
description: Find the authors' proposed model score for one benchmark and metric in a line-numbered paper excerpt. Return machine-readable JSON with evidence IDs. Use for scientific results-table extraction with a specified benchmark.
---

# Paper to matrix

1. Find the results table or quantitative passage. A table caption can appear after its rows. Base method selection on the caption and row labels such as Ours, Proposed or the paper's own model name.
2. Map the column headers before reading numbers. Follow the dataset group first and the metric second. For a split header, use both header lines to map columns from left to right. An adjacent parameter count, latency or aggregate is a different field.
3. Use the numerical cell for the proposed result. Exclude table decorations such as a trailing significance asterisk. Keep a printed percent sign and the printed decimal digits. If several proposed variants remain plausible or the passage contains no matching table, use the null answer.
4. Put only the line identifiers in the evidence array. A line with the number is required. A second identifier can cite the header when needed. Output raw JSON, with no Markdown fences, copied line text or commentary.

Example. Given a fictional numeric cell "L042 NewModel  83.0*" in the requested column, the answer is {"value":"83.0","lines":["L042"]}. When nothing establishes the value, the answer is {"value":null,"lines":[]}.
