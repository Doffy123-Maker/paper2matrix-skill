import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
import cost  # noqa: E402
import yaml  # noqa: E402

CFG = yaml.safe_load(open(ROOT / "config.yaml"))
P = CFG["pricing"]


def usage(inp, out, cw=0, cr=0):
    return {"input_tokens": inp, "output_tokens": out, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr}


def record(*calls, skill=None):
    return {"turns": [{"usage": u} for u in calls], "token_accounting": {"skill_load_tokens_billed": skill}}


def test_short_prompt_rates():
    got = cost.call_cost(usage(1_000_000, 1_000_000), {**P, "long_prompt_threshold_tokens": 10**9})
    assert abs(got - (P["input_usd_per_mtok"] + P["output_usd_per_mtok"])) < 1e-9


def test_long_prompt_rates_apply_above_threshold():
    t = P["long_prompt_threshold_tokens"]
    short = cost.call_cost(usage(t, 0), P)
    long = cost.call_cost(usage(t + 1, 0), P)
    assert abs(short - t * P["input_usd_per_mtok"] / 1e6) < 1e-12
    assert abs(long - (t + 1) * P["long_input_usd_per_mtok"] / 1e6) < 1e-12


def test_cache_fields_priced_with_multipliers():
    got = cost.call_cost(usage(0, 0, cw=10_000, cr=10_000), P)
    want = 10_000 * (P["cache_write_multiplier"] + P["cache_read_multiplier"]) * P["input_usd_per_mtok"] / 1e6
    assert abs(got - want) < 1e-12


def test_summary_projection_and_dry_runs_skipped():
    with tempfile.TemporaryDirectory() as d:
        bare = Path(d) / "bare.jsonl"
        skill = Path(d) / "skill.jsonl"
        bare.write_text("\n".join(json.dumps(r) for r in [
            record(usage(20_000, 2_000), skill=0),
            record(usage(30_000, 3_000), skill=0),
            {"dry_run": True, "request": {}},
        ]) + "\n")
        skill.write_text(json.dumps(record(usage(20_000, 1_000), usage(25_000, 1_000), usage(30_000, 2_000), skill=6_000)) + "\n")
        s = cost.summarise({"bare": [bare], "skill_v1": [skill]}, CFG)
        assert s["bare"]["runs"] == 2 and s["bare"]["skipped_without_usage"] == 1
        assert s["skill_v1"]["mean_calls"] == 3 and s["skill_v1"]["mean_input_tokens"] == 75_000
        p = cost.project(s, CFG, ["bare", "skill_v1", "skill_v2"], extra_runs=10)
        assert p["assumed_from_highest_mean"] == ["skill_v2"]
        n = CFG["data"]["n_heldout"] * len(CFG["run"]["seeds"])
        hi = s["skill_v1"]["mean_cost_usd"]
        want = n * (s["bare"]["mean_cost_usd"] + 2 * hi) + 10 * hi
        assert abs(p["total_usd"] - want) < 1e-9

        out = subprocess.run([sys.executable, str(ROOT / "eval" / "cost.py"), f"bare={bare}", f"skill_v1={skill}"],
                             capture_output=True, text=True, check=True).stdout
        assert "projection:" in out and "cap $" in out


def test_sonnet_projection_uses_its_prices_and_two_conditions():
    sys.path.insert(0, str(ROOT / "harness"))
    from run import load_config
    scfg = load_config(ROOT / "config.sonnet.yaml")
    sp = scfg["pricing"]
    assert abs(cost.call_cost(usage(20_000, 3_000), sp) - (20_000 * 2.00 + 3_000 * 10.00) / 1e6) < 1e-12
    with tempfile.TemporaryDirectory() as d:
        bare = Path(d) / "bare.jsonl"
        bare.write_text(json.dumps(record(usage(20_000, 3_000))) + "\n")
        s = cost.summarise({"bare": [bare]}, scfg)
        p = cost.project(s, scfg, scfg["run"]["conditions"], extra_runs=0)
        assert list(p["per_condition_usd"]) == ["bare", "skill_v2"]


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} passed")
