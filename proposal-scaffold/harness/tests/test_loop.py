"""Tests for the harness tool loop with a fake client (no API calls). Run: .venv/bin/python harness/tests/test_loop.py"""

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import anthropic
import jsonschema

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run  # noqa: E402

SKILLS_ROOT = HERE / "fixtures" / "skills"
PAPER = "We propose X. Table 1: X reaches 71.3 accuracy on ImageNet versus 69.0 for ResNet."
GOOD_JSON = json.dumps({
    "paper_id": "2611.00001v1",
    "task": "Image classification.",
    "rows": [{"dataset": "ImageNet", "baseline": "ResNet", "metric": "accuracy", "value": "71.3",
              "evidence": "X reaches 71.3 accuracy on ImageNet"}],
    "limitations": ["not stated"],
})


def message(content: list, stop_reason: str, n_in: int = 100, n_out: int = 20) -> anthropic.types.Message:
    return anthropic.types.Message.model_validate({
        "id": "msg", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
        "content": content, "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": n_in, "output_tokens": n_out},
    })


def tool_use(tid: str, name: str, inp: dict) -> dict:
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


class FakeClient:
    """Returns scripted responses in order and records every request."""

    def __init__(self, responses: list):
        self.responses = list(responses)
        self.requests = []
        self.messages = SimpleNamespace(create=self._create, count_tokens=self._count)

    def _create(self, **request):
        self.requests.append(copy.deepcopy({k: v for k, v in request.items() if k != "messages"})
                             | {"n_messages": len(request["messages"]), "messages": list(request["messages"])})
        return self.responses.pop(0)

    def _count(self, model, messages, system=None):
        text = messages[0]["content"] + (system or "")
        return SimpleNamespace(input_tokens=len(text) // 4 + 3)


def cfg(**harness_overrides) -> dict:
    c = run.load_config()
    c["harness"] = c["harness"] | harness_overrides
    return c


VALIDATOR = jsonschema.Draft202012Validator(json.loads((run.ROOT / "eval" / "schema.json").read_text()))


def test_tools_and_prompt_identical_except_skills_block():
    c = cfg()
    skills = run.discover_skills(SKILLS_ROOT)
    with_skill, _ = run.build_system_prompt(c, skills)
    bare, _ = run.build_system_prompt(c, {})
    assert "<name>demo-skill</name>" in with_skill and "(none)" in bare
    assert with_skill.replace(run.skills_block(skills), "") == bare.replace(run.NO_SKILLS_BLOCK, "")
    r1 = run.build_request(c, with_skill, [])
    r2 = run.build_request(c, bare, [])
    assert r1["tools"] == r2["tools"] and {k: v for k, v in r1.items() if k != "system"} == {k: v for k, v in r2.items() if k != "system"}


def test_bare_finishes_in_one_turn():
    client = FakeClient([message([{"type": "text", "text": GOOD_JSON}], "end_turn")])
    loop = run.run_loop(client, cfg(), "sys", {}, "2611.00001v1", PAPER, None)
    assert loop["final_stop_reason"] == "end_turn" and len(loop["turns"]) == 1
    rec = run.finish_record(loop, VALIDATOR)
    assert rec["schema_valid"] and rec["n_tool_calls"] == 0 and rec["usage"]["input_tokens"] == 100


def test_skill_reads_skill_md_runs_script_then_answers():
    skills = run.discover_skills(SKILLS_ROOT)
    client = FakeClient([
        message([tool_use("t1", "read_skill_file", {"skill": "demo-skill", "path": "SKILL.md"})], "tool_use"),
        message([tool_use("t2", "run_skill_script", {"skill": "demo-skill", "script": "count_words.py", "args": ["paper.txt"]})], "tool_use"),
        message([{"type": "text", "text": GOOD_JSON}], "end_turn"),
    ])
    loop = run.run_loop(client, cfg(), "sys", skills, "2611.00001v1", PAPER, None)
    assert loop["final_stop_reason"] == "end_turn" and len(loop["turns"]) == 3
    read_call = loop["turns"][0]["tool_calls"][0]
    assert not read_call["is_error"] and "Demo skill" in read_call["_result"]
    script_call = loop["turns"][1]["tool_calls"][0]
    assert not script_call["is_error"] and f"\n{len(PAPER.split())}\n" in script_call["_result"]
    # the tool result is sent back in a user message right after the assistant turn that asked for it
    last = client.requests[2]["messages"]
    assert last[-1]["role"] == "user" and last[-1]["content"][0]["tool_use_id"] == "t2"
    counter = run.TokenCounter(client, "claude-haiku-5-5")
    acc = run.token_accounting(loop, 40, 150, counter)
    k = read_call["result_tokens"]
    assert acc["skill_file_tokens_once"] == k and acc["skill_load_tokens_once"] == 40 + k
    # listing re-sent in all 3 calls; the SKILL.md result (turn 1) re-sent in calls 2 and 3
    assert acc["skill_load_tokens_billed"] == 40 * 3 + k * 2
    assert acc["task_input_tokens_billed"] == 300 - acc["skill_load_tokens_billed"]
    rec = run.finish_record(loop, VALIDATOR)
    assert rec["schema_valid"] and "_result" not in json.dumps(rec)


def test_path_traversal_rejected():
    skills = run.discover_skills(SKILLS_ROOT)
    hc = cfg()["harness"]
    for path in ("../../outside_secret.txt", str(HERE / "fixtures" / "outside_secret.txt"), "../demo-skill/../../outside_secret.txt"):
        out, err = run.execute_tool("read_skill_file", {"skill": "demo-skill", "path": path}, skills, HERE, hc)
        assert err and "outside" in out, path
    out, err = run.execute_tool("run_skill_script", {"skill": "demo-skill", "script": "../SKILL.md", "args": []}, skills, HERE, hc)
    assert err and "scripts/" in out
    out, err = run.execute_tool("read_skill_file", {"skill": "demo-skill", "path": "SKILL.md"}, {}, HERE, hc)
    assert err and "unknown skill" in out  # bare: no skills, every call fails


def test_max_turns_reached():
    skills = run.discover_skills(SKILLS_ROOT)
    asks = [message([tool_use(f"t{i}", "read_skill_file", {"skill": "demo-skill", "path": "SKILL.md"})], "tool_use") for i in range(5)]
    client = FakeClient(asks)
    loop = run.run_loop(client, cfg(max_turns=3), "sys", skills, "2611.00001v1", PAPER, None)
    assert loop["final_stop_reason"] == "max_turns" and len(loop["turns"]) == 3 and len(client.requests) == 3
    rec = run.finish_record(loop, VALIDATOR)
    assert rec["hit_max_turns"] and not rec["schema_valid"]


def test_script_timeout():
    skills = run.discover_skills(SKILLS_ROOT)
    out, err = run.execute_tool("run_skill_script", {"skill": "demo-skill", "script": "slow.py", "args": []},
                                skills, HERE, cfg(script_timeout_s=1)["harness"])
    assert err and "timed out" in out


def test_api_error_ends_loop():
    class Failing(FakeClient):
        def _create(self, **request):
            raise anthropic.APIConnectionError(request=None)
    loop = run.run_loop(Failing([]), cfg(), "sys", {}, "2611.00001v1", PAPER, None)
    assert loop["final_stop_reason"] == "error" and loop["error"].startswith("connection")


def test_sonnet_config_overrides_only_what_differs():
    main = run.load_config(run.ROOT / "config.yaml")
    sonnet = run.load_config(run.ROOT / "config.sonnet.yaml")
    assert sonnet["model"]["id"] == "claude-sonnet-5-5" and sonnet["model"]["reasoning_effort"] == "medium"
    assert sonnet["model"]["thinking"] == main["model"]["thinking"]
    assert sonnet["run"]["conditions"] == ["bare", "skill_v2"] and sonnet["run"]["seeds"] == main["run"]["seeds"]
    for section in ("harness", "budget", "data", "eval"):
        assert sonnet[section] == main[section], section
    assert "base" not in sonnet


def test_condition_outside_config_is_refused():
    import subprocess
    r = subprocess.run([sys.executable, str(run.ROOT / "harness" / "run.py"), "--config", str(run.ROOT / "config.sonnet.yaml"),
                        "--condition", "skill_v1", "--pdf", str(HERE / "fixtures" / "outside_secret.txt"), "--dry-run"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "not part of config.sonnet.yaml" in r.stderr


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} passed")
