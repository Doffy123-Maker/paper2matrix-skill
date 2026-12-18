---
name: paper-to-matrix
description: Extract the authors' proposed method's numeric result for one benchmark and metric from a line-numbered scientific paper excerpt.
---

# Paper to matrix

1. Locate the named results table if the request supplies a table number. Look at its caption and the surrounding dataset and metric labels.
2. Identify the authors' proposed system. Use row labels, the caption and nearby prose to distinguish it from prior systems and ablations.
3. Find the intersection of the requested dataset and metric with the proposed method. Copy the score at its original scale and precision, without computing or converting it.

Example (fictional). The query asks for dataset B, metric F1. The header line is "Model | A: Acc F1 | B: Acc F1" and the proposed method's line is "L012 Ours | 80.1 75.2 | 82.3 77.9". Dataset B is the second group, so its numbers are 82.3 and 77.9, and F1 is the second of them: the answer is {"value":"77.9","lines":["L012"]}.
