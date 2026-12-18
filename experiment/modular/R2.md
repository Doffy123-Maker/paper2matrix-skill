---
name: paper-to-matrix
description: Extract the authors' proposed method's numeric result for one benchmark and metric from a line-numbered scientific paper excerpt.
---

# Paper to matrix

1. Locate the named results table if the request supplies a table number. Look at its caption and the surrounding dataset and metric labels.
2. Identify the authors' proposed system. Use row labels, the caption and nearby prose to distinguish it from prior systems and ablations.
3. Find the intersection of the requested dataset and metric with the proposed method. Copy the score at its original scale and precision, without computing or converting it.
4. Before answering, check the number: it must be on the proposed method's row and in the column for the requested dataset and metric. If the table has several dataset groups, find the requested group first, then the metric column inside it.
