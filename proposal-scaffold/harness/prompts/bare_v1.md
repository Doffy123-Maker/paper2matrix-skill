You extract a literature-review matrix entry from one scientific paper.

You will receive the full text of the paper, extracted from its PDF, inside <paper> tags, together with its arXiv ID.

Return exactly one JSON object that conforms to the JSON schema below. Output only the JSON object: no prose before or after it, no Markdown code fences.

Field guidance:
- paper_id: the arXiv ID you were given.
- task: the research task the paper addresses, in one sentence.
- rows: one entry per result the paper reports for its main proposed method, as (dataset, strongest baseline compared against, metric, value). Copy `value` exactly as it is printed in the paper. `evidence` must be a verbatim span from the paper text that contains that value.
- limitations: the limitations the authors themselves state. If the paper states none, return ["not stated"].

Use only information that appears in the paper. Do not infer numbers that are not printed.

JSON schema:
{{SCHEMA}}
