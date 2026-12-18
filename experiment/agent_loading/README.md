# agent_loading/

**Used in the report (Section 5.3):** Claude Haiku and Sonnet, Claude Code CLI, medium effort, one run per task, conditions `bare` (no skill, no output format), `format_only` and `final` (skill folders in `../skill/`).

| Folder | Model | Split |
|---|---|---|
| `results/bonus_train_haiku/` | Haiku | iteration set, 30 queries |
| `results/bonus_train_sonnet/` | Sonnet | iteration set, 30 queries |
| `results/bonus_test_haiku/` | Haiku | test set, 22 queries |
| `results/bonus_test/` | Sonnet | test set, 22 queries |

Each folder has `runs.json` (every answer, tool call and token count), `summary.json`, `loading_analysis.json` (scores from `score_loading.py`) and `run.log`.

---

## Earlier pilot (not used in the report)


The one gap the main study cannot close by running more inference.

`evaluate.py` concatenates `SKILL.md` into the system prompt on **every** call. Brief A9 defines a
skill as a folder "that an agent loads only when a task matches", and asks for "the skill's own
token cost **at load**". Under unconditional injection there is no loading decision, the
`description` field is inert, and `WHEN_TO_USE.md`, `examples/` and `scripts/check_answer.py` are
never opened. So the pre-registered result is a statement about the skill's **instruction text**,
not about the Agent Skills mechanism.

This directory measures the mechanism instead, in a host that implements the standard.

## Design

| | |
|---|---|
| Host | Claude Code CLI (`claude -p`), skill installed at `.claude/skills/paper-to-matrix/` |
| Skill | `skill/v2/paper-to-matrix`, byte-identical to the evaluated version |
| Matched tasks | the first 10 held-out probes, worded as a user would ask |
| Near-miss controls | 5 tasks on the **same** `page.txt` in the same domain that are not results extraction |
| Far controls | 5 unrelated tasks |
| Recorded per task | whether the `Skill` tool fired, which skill files were read, whether `check_answer.py` was executed, tokens, cost, wall-clock |

The near-miss controls are what makes the trigger test informative. A host that loads the skill for
"how many lines does page.txt have?" is not matching on the description, it is matching on the file.

## What it can and cannot show

It **can** show that the description triggers loading, what loading actually costs when it is paid
only on matching tasks, and whether the bundled script is reachable. It **cannot** extend the
three-condition comparison: different model, different harness, n = 20, no held-out claim. Results
are reported separately and never pooled with the main table.

One prediction worth recording before the run: `SKILL.md` never instructs the agent to run
`scripts/check_answer.py`. If the validator is not executed, that is a finding about this skill's
design, not about the host -- and it points at the one change a v3 should make, since output-contract
compliance is the only benefit the main study could measure.

## Run it

Requires an authenticated Claude Code CLI (`claude` then `/login`; a 401 means the stored token
expired). Costs a few cents per task and is capped by `--budget`.

```bash
cd experiment && python3 restore_frozen.py --manifest source_manifest.json --lock locked_conditions.json --out replay_corpus
```

```bash
cd experiment/agent_loading && python3 run_loading_demo.py --corpus ../replay_corpus --out results --matched 10
```

## Results

Run 2026-12-04, Claude Code CLI, model `sonnet`, 20 tasks, total cost $1.14.

### 1. The description triggers loading, and nothing else does

| Task kind | n | Skill loaded |
|---|---:|---:|
| matched | 10 | **10** |
| near-miss (same `page.txt`, same domain) | 5 | **0** |
| far control | 5 | **0** |

Perfect separation. The near-misses matter: asked "how many numbered lines does page.txt have?" the
agent ran `wc -l` and answered 72; asked to list the table numbers it used Grep and Read. It handled
every one of them competently **without** loading the skill. So the host is matching on the
`description` field, not on the presence of the file — the mechanism the main harness bypasses is
real and it discriminates.

### 2. The skill's token cost, measured at load

Counted with the study's own tokenizer, so these are comparable to the +312 per query in the main
table:

| | tokens |
|---|---:|
| `name` + `description`, charged on **every** task | **48** |
| full `SKILL.md`, charged **only when loaded** | **307** |
| `WHEN_TO_USE.md` / `examples/example.json` / `scripts/check_answer.py` | 143 / 81 / 466 |

The main table's "+312 tokens per query" is an **injection** cost. Under the standard the same skill
costs 48 per task plus 307 on matching tasks only — on a workload where one task in ten matches,
about **79 tokens per task, a quarter of what we reported**. The brief asks for the cost "at load";
this is it, and the pre-registered number overstates it.

Worth placing beside this: the `bare_format` sentence that reproduces the skill's entire measured
benefit costs **44 tokens** — slightly less than the 48 this skill spends merely advertising itself.

### 3. The bundled validator is never executed

`scripts/check_answer.py` ran **0 times in 20 tasks**, as predicted before the run. Three tasks did
use Bash, none of them for the checker. The cause is in the skill, not the host: `SKILL.md` describes
the output contract but never tells the agent to verify against it, and `WHEN_TO_USE.md` only says
the checker is "provided for reuse". A skill that ships a validator and does not instruct the agent
to run it gets no benefit from shipping it.

**This is the concrete v3 change.** Output-contract compliance is the only benefit the main study
could measure, and the one artifact that would enforce it is inert.

### 4. The output contract is violated even here

Scored with `evaluate.py`'s own checker on the 10 matched probes:

| | |
|---|---:|
| strict valid (whole response is raw JSON) | **5/10** |
| strict exact | 4/10 |
| relaxed numeric exact | 5/10 |

Half the responses emit the correct JSON object and then keep talking, and one states the right
number in prose with no JSON at all — the same class of failure as the `bare` condition in the main
table, from a much stronger model that had the skill loaded and whose step 4 says "no commentary".
The output-contract problem is not an artifact of a 3B model.

### 5. What a tool-using agent does with an unanswerable probe

Of the 10 matched probes, 4 are ones where the reference value is not on the supplied page (the
retrieval failures the oracle ablation repairs). On 3 of those 4 the agent **said so** — "Tables 2
and 3 hold the SwDA and MRDA results, but those tables aren't in the excerpt" — instead of guessing.
On the 6 answerable probes it got 5 numerically right, and the sixth states the correct value in
prose. The mlx conditions hallucinated on these instead, which the contamination probe traced to
metric priors.

Read this as a host-and-model observation, not as a comparison: different model, tools available,
no token cap, n = 10. It is reported here and never pooled with the three-condition table.

## The bonus condition: all three conditions in the second agent

Run 2026-12-04, Claude Code CLI, model `sonnet`, the **full 30 held-out probes** per condition,
90 tasks, $5.85. `bare` installs no `.claude/skills/` at all, so the host has nothing to load; `v1`
and `v2` install that skill folder unchanged.

The account's 5-hour usage limit cut 10 of `v2`'s probes on the first attempt. Those runs make no
tool call, cost nothing and return a usage-limit notice; `score_loading.py` detects that shape and
excludes it from every count rather than scoring a partial condition. They were **re-run after the
limit reset** with `--probe-ids` and the limited records replaced, so all three conditions below are
complete at n = 30 and nothing is imputed.

| | `bare` | `v1` | `v2` |
|---|---:|---:|---:|
| probes | 30 | 30 | 30 |
| skill loaded | 0 (none installed) | **30/30** | **30/30** |
| **strictly valid** (whole response is the JSON object) | **0** | **0** | **10** |
| strict exact | 0 | 0 | **8** |
| parseable object *anywhere* (fenced or in prose) | 0 | 18 | 20 |
| on answerable probes: states the correct number | **22/22** | **22/22** | **20/22** |
| cost | $1.86 | $2.07 | $1.93 |

### What it shows

**The main finding replicates in a completely different agent.** Swap a 3B local model under
unconditional injection for a frontier model that loads the skill on demand and has Grep, Read and
Bash, and the shape of the result is unchanged: the bare agent already finds the number — 22 of 22
answerable probes, stated in prose — and what the skill adds is that the answer comes back in a
form a program can accept. `bare` is strictly valid **0 times out of 30**; only `v2` is ever
strictly valid, **10 out of 30**.

**And the eval-driven revision shows up more sharply here than in the main table.** `v1` loads on
every single probe and still produces **zero** strictly valid responses: it emits the object inside
a fence or after a paragraph 18 times out of 30. Loading the skill is not the thing that helps —
`v1` proves the mechanism can fire perfectly and change nothing a program can use. `v2`'s step 4 is
the entire difference, and it is still only 33% effective.

**The cost of the contract is a little recall.** `v2` names the correct number on 20 of 22
answerable probes against `bare`'s 22 of 22: tightening the output shape loses two. That is the
same trade the main study saw from the other side, where the format sentence raised validity
without raising accuracy.

**Three caveats, all of which cut against over-reading the table.**

1. `bare` here is a plain agent with no instructions at all. The main study's `bare` shares the
   JSON output contract in `BASE` with every other condition, to keep the budget matched. So the
   `bare` column is not comparable across the two tables: it is 0 valid here because nothing ever
   asked for JSON, and 0 valid there for formatting reasons despite being asked.
2. "States the correct number anywhere" rewards verbosity. `bare` writes several paragraphs and
   names many numbers; `v2` often emits one object. Read the 22/22 as an upper bound on "did the
   agent find it", never as task success — which is exactly why the strict metric exists.
3. n is 30 per condition, one run each, greedy settings not available, no uncertainty interval.

**`scripts/check_answer.py` ran 0 times in 110 tasks** across both runs in this directory.

## Honest limits of this demo

- One host. "The same file works in Claude Code, Codex, Cursor" is the standard's portability claim;
  one host does not test portability. The transfer that *was* measured is large in its own right --
  Qwen2.5-3B-4bit under injection to a frontier model that loads on demand and has tools, with the
  skill folder unchanged -- but a Codex run would test the claim as the brief words it, and the
  harness is host-agnostic apart from the `claude` invocation in `invoke()`.
- 10 of `v2`'s probes were lost to a usage limit on the first attempt and re-run after it reset; the detector that excludes limited runs is in `score_loading.py` and reports a count, so a partial run can never be read as a score.
- n = 10 matched, one run each, no blinded rubric, no uncertainty interval. Nothing here is a
  held-out result.
- The model differs from the main study, so the accuracy numbers in sections 4 and 5 cannot be
  attributed to the loading mechanism.

## Files

| File | Purpose |
|---|---|
| `run_loading_demo.py` | Drives the host over matched and control tasks, records loading, tool use and cost |
| `controls.json` | The 5 near-miss and 5 far control tasks |
| `score_loading.py` | Scores the matched answers with the study's own strict and relaxed checks |
| `results/trigger/runs.json` | Every task: prompt, tool calls, tokens, cost, final text |
| `results/trigger/summary.json` | Loading rates by task kind |
| `results/trigger/loading_analysis.json` | Scored answers and the loading summary |
| `results/second_agent/` | The three-condition bonus run: every task, the summary and the scored answers |

Replay the scores with no network and no cost:

```bash
cd experiment/agent_loading && python3 score_loading.py --runs results/trigger/runs.json --corpus ../replay_corpus --out replay_loading.json && cmp replay_loading.json results/trigger/loading_analysis.json
```
