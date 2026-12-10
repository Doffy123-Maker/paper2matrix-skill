---
name: paper-to-matrix
description: Extract a proposed method's numeric benchmark result with evidence from a line-numbered scientific paper excerpt. Use for a query that names a task, evaluation dataset and metric, with an optional table number.
---

# Paper to matrix

1. Locate the named results table if the request supplies a table number. Look at its caption and the surrounding dataset and metric labels.
2. Identify the authors' proposed system. Use row labels, the caption and nearby prose to distinguish it from prior systems and ablations.
3. Find the intersection of the requested dataset and metric with the proposed method. Copy the score at its original scale and precision, without computing or converting it.
4. Cite the shortest set of supplied line IDs that includes the printed number. If the excerpt does not establish the cell, return a null value and an empty evidence list.
5. Return the requested JSON object. Keep the score as a string.
