# harness/

Runs one experimental condition over a split (or a single PDF) through a tool loop and writes one trace line per paper and seed, so every number in the results can be traced back to the exact requests, tool calls and output.

## What exists

| File | Purpose |
|---|---|
| `run.py` | The runner: load config → discover the condition's skills → build the system prompt → for each paper and seed, run the tool loop → parse and validate the final JSON → account tokens → append trace |
| `prompts/agent_v1.md` | **The prompt in use**, the same for every condition. `{{SCHEMA}}` is replaced with `eval/schema.json` and `{{SKILLS}}` with the `<available_skills>` block at run time. Never edit in place: a changed prompt gets a new file (`agent_v2.md`) and a new `harness.prompt_file` in `config.yaml` |
| `prompts/bare_v1.md` | The single-call prompt written before the skill-loading decision. Kept for the record; runs made with it were pipeline tests only and are not baselines. `run.py` no longer uses it |
| `tests/test_loop.py` | Tests with a fake client (no API calls) and a fixture skill in `tests/fixtures/skills/demo-skill/` |

All three conditions are implemented. `skill_v1` / `skill_v2` stop with a clear message until a skill folder with a `SKILL.md` exists under `skill/v1/` / `skill/v2/`.

## How to run

```bash
# check the first request without spending anything (no API key needed)
.venv/bin/python harness/run.py --pdf path/to/paper.pdf --dry-run

# one condition on the dev split, all seeds from config.yaml
.venv/bin/python harness/run.py --condition bare --split dev
.venv/bin/python harness/run.py --condition skill_v1 --split dev

# held-out papers are only read when asked for explicitly
.venv/bin/python harness/run.py --condition skill_v2 --split heldout

# second model (Claude Sonnet 5.5): same commands plus --config; only bare and skill_v2 are allowed
.venv/bin/python harness/run.py --config config.sonnet.yaml --condition bare --split heldout

# tests
.venv/bin/python harness/tests/test_loop.py
```

Options: `--seeds 0 1`, `--limit N` (first N papers), `--run-id NAME`, `--traces-dir DIR` (use a scratch directory for tests so `traces/` only holds real runs).

Credentials: the SDK reads `ANTHROPIC_API_KEY` from `.env` (copy `.env.example`) or the environment.

**Contract with step ②.** `data/splits/{dev,heldout}.json` is a list (or `{"papers": [...]}`) of entries with `arxiv_id` (or `id`), optional `version`, optional `pdf_path` (default `data/raw/pdfs/<paper_id>.pdf`) and optional `sha256`. **Paper ID convention (all scripts):** `paper_id` = arXiv ID + version, e.g. `2611.01234v1`. It names the PDF (`data/raw/pdfs/<paper_id>.pdf`), the gold file (`data/gold/<paper_id>.json`) and the `paper_id` field in traces and in `eval/schema.json`, so a later arXiv revision can never be mixed with the frozen one. When `sha256` is present the harness refuses to run on a PDF whose hash differs from the frozen split.

## The loop

For each paper and seed:

1. A fresh temporary working directory is created with the paper text as `paper.txt` and the PDF as `paper.pdf`.
2. The first request is: frozen system prompt + both tools + one user message with the arXiv ID and the full paper text in `<paper>` tags.
3. While the model stops with `tool_use`, every `tool_use` block in that response is executed and all results go back in **one** user message (`is_error: true` on failed calls). The assistant's full `content` is appended unchanged, thinking blocks included, as the API requires for a tool loop with adaptive thinking.
4. The loop ends when the model ends its turn (`end_turn`, or `max_tokens` / `refusal`, which are recorded); its text is the final answer and is parsed as JSON. It also ends on an API error after retries, or after `harness.max_turns` model calls; both count as "no answer" (`schema_valid: false`, empty prediction for scoring), never as skipped.

This is a hand-written loop, not the SDK's beta tool runner: the experiment needs every request to be identical across conditions and every turn's usage and tool results logged, which is simplest to guarantee in code we own.

### What is identical across conditions

The model, effort, thinking, `max_tokens`, `max_turns`, the tools (same names, descriptions and schemas, `strict: true`), the prompt template, and the user message. The **only** difference is the `<available_skills>` block: `(none)` for `bare`, one `<skill><name>…</name><description>…</description></skill>` entry per skill for `skill_v1` / `skill_v2`. `tests/test_loop.py` checks this. In `bare`, any tool call returns an "unknown skill" error.

### Tools

| Tool | Input | What it does | Guards |
|---|---|---|---|
| `read_skill_file` | `skill`, `path` | Returns a text file from the named skill's folder (SKILL.md, references, examples) | Path is resolved and must stay inside the skill folder (`..` and absolute paths rejected); output truncated at `harness.tool_output_max_chars` (20 000) with a note |
| `run_skill_script` | `skill`, `script`, `args` (list of strings) | Runs a file from the skill's `scripts/` folder (`.py` with the venv's Python, `.sh` with bash) in the per-run working directory; returns exit code, stdout and stderr | Script must resolve inside `scripts/`; list arguments, no shell; `harness.script_timeout_s` (60 s) timeout; `ANTHROPIC*` environment variables removed; non-zero exit or timeout is returned with `is_error: true`; output truncated as above |

A skill is any direct subfolder of `skill/v1/` (or `skill/v2/`) that contains a `SKILL.md` with YAML frontmatter `name` and `description`, as in the agentskills.io specification. Its frontmatter is what goes into the listing; the body is read only if the model asks for it (progressive disclosure).

### Loop limit: `max_turns: 8`

A skill run plausibly needs: read SKILL.md (1), read one or two examples (2–3), run a script or two, e.g. schema validation of a draft and a second validation after fixing it (4–5), answer (6). Eight calls leave room for one repair round after a failed validation while capping cost at 8 calls per paper. `bare` normally needs one call. The cap is the same in every condition. A run that hits it is reported (`hit_max_turns`) and counts as no answer. `budget.max_calls_per_paper` was removed: in a loop the per-paper call budget is `max_turns`, and the actual number of calls each condition uses is a measured outcome, not something to equalise.

## API settings and why

All values come from `config.yaml`; they are the same for every condition.

| Setting | Value | Why |
|---|---|---|
| `model` | `claude-haiku-5-5` | Team decision (cost) |
| `output_config.effort` | `medium` | Team decision. It is also Haiku 5.5's default, but it is sent explicitly so a change of default cannot change our runs |
| `thinking` | `{"type": "adaptive"}` | Haiku 5.5 runs adaptive thinking by default; a fixed `budget_tokens` is rejected by this model |
| `max_tokens` | 16000 per call | Thinking tokens count toward this cap; a low cap would cut the JSON off mid-way. A truncated output shows up as `stop_reason: "max_tokens"` in the trace |
| `tool_choice` | not sent (`auto`) | Forced tool use is not needed: the skill should be used only if the model judges it relevant, as in a real skill runtime |
| sampling (`temperature` etc.) | not sent | Haiku 5.5 rejects non-default sampling values, so runs cannot be seeded at the API. A "seed" in this repo is a repeat index: each seed is an independent run with an identical first request, and the spread across seeds measures run-to-run variance |
| structured outputs (`output_config.format`) | not used | Forcing the schema at the API would make schema validity 100% by construction and remove one of the things a skill may improve. The model is asked for JSON in the prompt; validity is measured |
| prompt caching | not used | Every token is billed at the normal input rate, so `usage` reflects the full cost of re-sending the conversation each turn and the skill-load accounting below stays simple |
| PDF input | text extracted with `pypdf`, page markers `[page N]` | The same text is what the grounding check matches against, and it is cheap. Sending the PDF as a native `document` block is an alternative, but then our substring checks would run on a different text than the model saw |
| retries | SDK default policy, `max_retries: 2` | 429 / 5xx / connection errors are retried by the SDK; a call that still fails is logged with `error` and ends the run as a failure, not silently dropped |

The full paper text is sent untruncated in every condition. Papers have 8–12 main-text pages and at most 30 pages in total (see `data/README.md`), far inside the model's context window.

## Trace format

One JSON object per line in `traces/<model>/<condition>/<run_id>.jsonl` (e.g. `traces/claude-haiku-5-5/bare/…`), one line per (paper, seed). The `config` field records which config file produced the run.

## Two models: `config.yaml` and `config.sonnet.yaml`

`config.yaml` is the main experiment (Claude Haiku 5.5). `config.sonnet.yaml` names `base: config.yaml` and overrides only the model, its prices and the condition list; everything else — prompt, tools, `max_tokens`, `max_turns`, data and eval settings — is inherited, so the two runs cannot drift apart. `run.py`, `eval/cost.py` and `eval/agreement.py` all load configs through `run.load_config`, which applies the override. `run.py` refuses a condition that the chosen config does not list, so `skill_v1` cannot be run on Sonnet by accident.

Sonnet 5.5 defaults to effort `high`; the override sets `medium` explicitly so both models run at the same effort. Server-side refusal fallbacks (which Anthropic suggests for Sonnet 5.5) are deliberately not enabled: a fallback would silently answer with a different model in the middle of the experiment. A refusal is logged as a failed run instead.

| Field | Meaning |
|---|---|
| `run_id`, `timestamp`, `condition`, `split`, `paper_id`, `seed`, `dry_run` | identification |
| `model`, `effort`, `thinking`, `max_tokens`, `max_turns` | request settings |
| `prompt_path`, `system_prompt_sha256` | which frozen prompt was used (the hash covers the schema and the skills block inserted into it) |
| `skills` | per skill: `name`, `dir`, `skill_md_sha256`, so a trace pins the exact skill version |
| `pdf_sha256`, `paper_text_sha256`, `paper_text_chars` | which input was used; the text can be regenerated from the PDF and checked against the hash |
| `request` | dry-run only: the full first request that would have been sent |
| `turns` | one entry per model call: `turn`, `request_id`, `response_model`, `stop_reason`, `latency_s`, `usage`, `text`, and `tool_calls` (each: `id`, `name`, `input`, `is_error`, `result_chars`, `result_sha256`, `result_preview` = first 300 characters, `result_tokens` in real runs). A failed call has `error` instead |
| `n_turns`, `n_tool_calls`, `final_stop_reason`, `hit_max_turns` | loop summary; `final_stop_reason` is `end_turn`, `max_tokens`, `refusal`, `max_turns` or `error` |
| `usage` | summed over all calls: `input_tokens`, `output_tokens` (includes thinking), `cache_creation_input_tokens`, `cache_read_input_tokens` |
| `latency_s` | summed model-call latency (tool execution time is not included) |
| `raw_output` | the final message's text, unmodified |
| `parsed`, `parse_error`, `schema_valid`, `schema_errors` | result of parsing `raw_output` as JSON (a surrounding Markdown code fence is tolerated) and validating it against `eval/schema.json` |
| `error` | API error after retries, or `null` |
| `token_accounting` | see below |

Real runs store hashes and sizes, not the paper text or full tool results, to keep traces small. Skill files are versioned in the repository and pinned by `skill_md_sha256`; the paper text can be rebuilt from the PDF.

## Token accounting

**Skill-load tokens** = the skill listing in the system prompt + every successful `read_skill_file` result. Everything else (the frozen prompt, the paper, script outputs, the model's own messages) is **task** input. Script outputs are also counted separately (`script_output_tokens_once`) so the cost of running skill scripts is visible. They can only add tokens: the full paper is already in the first message of every condition.

Fields in `token_accounting`:

| Field | Meaning |
|---|---|
| `method` | `count_tokens` in real runs; `chars_only` in dry runs (no API access) |
| `n_calls`, `total_input_tokens`, `total_output_tokens` | from `usage`, summed over calls (input includes cache fields, which are zero because caching is off) |
| `skill_listing_tokens` | tokens the skills block adds to the system prompt: `count_tokens` with this condition's system prompt minus `count_tokens` with the bare system prompt. 0 for `bare` |
| `skill_file_tokens_once` | sum over `read_skill_file` results of their token count, each counted once |
| `skill_load_tokens_once` | listing + skill files, each counted once: the cost of the skill's content |
| `skill_load_tokens_billed` | listing × number of calls + each skill-file result × number of later calls that re-sent it: what the skill actually cost in billed input |
| `task_input_tokens_billed` | `total_input_tokens − skill_load_tokens_billed` |
| `script_output_tokens_once` | sum over `run_skill_script` results, each counted once |
| `*_chars` | the same pieces in characters (always filled, also in dry runs) |

**Method.** A text's token count is `count_tokens(model, [user: text]) − count_tokens(model, [user: "."])`, using the run's model, so the per-message wrapper is subtracted. The `count_tokens` endpoint is the model's own tokenizer (no third-party tokenizer).

**Limits.**
- A tool result is sent wrapped in a `tool_result` block; the wrapper's few tokens are not attributed to the skill.
- The `_billed` figures assume no prompt caching (true here). With caching, re-sent content would be billed at the cache-read rate instead.
- Thinking tokens are part of `output_tokens`; they are not split between skill and task, because the API reports them only as a total.
- `count_tokens` is a separate, free API call per counted piece; it is rate limited, which can slow a run that reads many skill files.

## Loading a skill: options (decided 2026-11-18: option C)

An Agent Skill works by **progressive disclosure**: only the skill's `name` and `description` sit in context; the agent reads `SKILL.md` when the task matches, and may then read further files or run bundled scripts. How we reproduce that decides what "the skill is the only difference" means and how skill-load tokens are counted.

| Option | How | For | Against |
|---|---|---|---|
| **A. Anthropic API Agent Skills** | Upload the folder through the Skills API, then call the Messages API with `container={"skills": [...]}` and the code-execution tool | The provider's own skill runtime; bundled scripts run in Anthropic's sandbox | The bare condition must get the same code-execution tool and container to stay comparable; the PDF has to be uploaded into the container; multi-turn `pause_turn` handling; extra container cost; support for `claude-haiku-5-5` with code execution and custom skills is **not yet verified** |
| **B. Claude Agent SDK (Claude Code as a library)** | Put the folder in a skills directory the SDK loads; bare = same SDK with no skill | Exactly the runtime the skill is published for; the same folder also runs in Claude Code | Large built-in system prompt and tools inflate and blur token counts; whether the model chooses to load the skill becomes a confound (also a finding); its code is outside what this harness uses |
| **C. Our own tool loop (chosen)** | Put each skill's `name` + `description` in the system prompt; give the model two tools, `read_skill_file` and `run_skill_script`, executed locally in the skill folder; loop until the model returns the JSON | Same Messages API call, model and prompt as `bare`; skill-load tokens are exactly measurable (every `read_skill_file` result is a counted tool result); cheap; works with Haiku 5.5 today | We implement progressive disclosure ourselves, so it must follow the agentskills.io spec closely; a reviewer may ask whether results transfer to real runtimes (answered by the Claude Code transfer condition) |

## Decisions (2026-11-18)

1. **Main comparison uses option C, and `bare` gets the same tool loop with an empty skill list.**
   *Why:* the request, tools, loop, model and prompt are then identical across bare / v1 / v2, so the skill is the only difference; every skill file the model reads arrives as a counted tool result, so skill-load tokens are measured exactly; and it runs on Haiku 5.5 today. Option A was not chosen because Haiku 5.5 support for custom skills with code execution is unverified and the container adds cost and moving parts; option B was not chosen for the main comparison because its large built-in system prompt and tools blur the token counts.
   *Done:* `agent_v1.md` replaced `bare_v1.md` as the prompt in use.
2. **Structured outputs stay off; schema validity is measured.**
   *Why:* forcing the schema at the API would make validity 100% by construction and hide one of the things a skill may improve.
3. **Cross-harness transfer runs in Claude Code with `claude-haiku-5-5` at effort medium.**
   *Why:* keeping the model and effort fixed makes the harness the only change, so a difference can be attributed to the runtime. **Codex is an optional stretch condition**; because Codex runs OpenAI models, it changes harness and model at once, and the report must label it as such.
4. **"Seed" means repeat index.**
   *Why:* Haiku 5.5 rejects non-default sampling parameters, so runs cannot be seeded at the API. Each seed is an independent run with an identical first request; the spread across seeds is reported as run-to-run variance.

Decisions made while building the loop (2026-11-18), with reasons, are in the sections above: hand-written loop instead of the beta tool runner (The loop), `max_turns: 8` and removal of `budget.max_calls_per_paper` (Loop limit), prompt caching off and `tool_choice` left at `auto` (API settings), and the `count_tokens` difference method (Token accounting).
