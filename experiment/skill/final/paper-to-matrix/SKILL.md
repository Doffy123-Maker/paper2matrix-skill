---
name: paper-to-matrix
description: Extract the authors' proposed method's numeric result for one benchmark and metric from a line-numbered scientific paper excerpt.
---

# Paper to matrix

1. Locate the named results table if the request supplies a table number. Look at its caption and the surrounding dataset and metric labels.
2. Identify the authors' proposed system. Use row labels, the caption and nearby prose to distinguish it from prior systems and ablations.
3. Find the intersection of the requested dataset and metric with the proposed method. Copy the score at its original scale and precision, without computing or converting it.
4. In "lines", give one or two line IDs, each copied exactly as printed and in quotes, such as "L042": the line with the number, plus its header line only if needed. Never list a range of lines.

Output raw JSON only, with no Markdown fences, no copied line text and no commentary. Put only line identifiers in the evidence array. Example: {"value":"83.0","lines":["L042"]}
