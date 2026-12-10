"""API cost per condition from harness traces, and a projection to the full experiment."""
import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
from run import load_config  # noqa: E402  (same base/override merging as the harness)


def call_cost(usage: dict, p: dict) -> float:
    uncached = usage.get("input_tokens", 0)
    written = usage.get("cache_creation_input_tokens", 0) or 0
    read = usage.get("cache_read_input_tokens", 0) or 0
    prompt = uncached + written + read
    long = prompt > p["long_prompt_threshold_tokens"]
    in_rate = p["long_input_usd_per_mtok"] if long else p["input_usd_per_mtok"]
    out_rate = p["long_output_usd_per_mtok"] if long else p["output_usd_per_mtok"]
    usd = (uncached + written * p["cache_write_multiplier"] + read * p["cache_read_multiplier"]) * in_rate
    usd += usage.get("output_tokens", 0) * out_rate
    return usd / 1e6


def run_summary(rec: dict, p: dict) -> dict | None:
    """One paper × seed record; None for dry runs, which carry no usage."""
    calls = [t["usage"] for t in rec.get("turns", []) if t.get("usage")]
    if not calls:
        return None
    acc = rec.get("token_accounting") or {}
    return {
        "cost_usd": sum(call_cost(u, p) for u in calls),
        "calls": len(calls),
        "input_tokens": sum(u.get("input_tokens", 0) + (u.get("cache_creation_input_tokens") or 0)
                            + (u.get("cache_read_input_tokens") or 0) for u in calls),
        "output_tokens": sum(u.get("output_tokens", 0) for u in calls),
        "skill_load_tokens_billed": acc.get("skill_load_tokens_billed"),
        "long_prompt_calls": sum(1 for u in calls if u.get("input_tokens", 0) + (u.get("cache_creation_input_tokens") or 0)
                                 + (u.get("cache_read_input_tokens") or 0) > p["long_prompt_threshold_tokens"]),
    }


def summarise(sources: dict[str, list[Path]], cfg: dict) -> dict:
    p = cfg["pricing"]
    out = {}
    for cond, paths in sources.items():
        runs, skipped = [], 0
        for path in paths:
            for line in path.read_text().splitlines():
                if not line.strip():
                    continue
                s = run_summary(json.loads(line), p)
                if s is None:
                    skipped += 1
                else:
                    runs.append(s)
        if not runs:
            out[cond] = {"runs": 0, "skipped_without_usage": skipped}
            continue
        mean = lambda k: statistics.mean(r[k] for r in runs)
        skill = [r["skill_load_tokens_billed"] for r in runs if r["skill_load_tokens_billed"] is not None]
        out[cond] = {
            "runs": len(runs),
            "skipped_without_usage": skipped,
            "observed_cost_usd": sum(r["cost_usd"] for r in runs),
            "mean_cost_usd": mean("cost_usd"),
            "max_cost_usd": max(r["cost_usd"] for r in runs),
            "mean_calls": mean("calls"),
            "mean_input_tokens": mean("input_tokens"),
            "mean_output_tokens": mean("output_tokens"),
            "mean_skill_load_tokens_billed": statistics.mean(skill) if skill else None,
            "long_prompt_calls": sum(r["long_prompt_calls"] for r in runs),
        }
    return out


def project(summary: dict, cfg: dict, conditions: list[str], extra_runs: int) -> dict:
    """Cost of the held-out comparison (+ extra runs, e.g. dev iterations), using each condition's mean cost per run.
    A condition with no observed runs is projected with the highest observed mean, so the estimate errs high."""
    observed = {c: s["mean_cost_usd"] for c, s in summary.items() if s.get("runs")}
    if not observed:
        return {}
    fallback = max(observed.values())
    runs_per_condition = cfg["data"]["n_heldout"] * len(cfg["run"]["seeds"])
    per_cond = {c: observed.get(c, fallback) * runs_per_condition for c in conditions}
    total = sum(per_cond.values()) + extra_runs * fallback
    return {
        "runs_per_condition": runs_per_condition,
        "per_condition_usd": per_cond,
        "extra_runs": extra_runs,
        "assumed_from_highest_mean": [c for c in conditions if c not in observed],
        "total_usd": total,
        "cap_usd": cfg["budget"]["api_spend_cap_usd"],
        "within_cap": total <= cfg["budget"]["api_spend_cap_usd"],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sources", nargs="+", help="condition=trace.jsonl (repeat a condition to pool several files)")
    ap.add_argument("--extra-runs", type=int, default=0, help="runs beyond the held-out comparison to budget for (dev iterations, transfer test)")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--out", help="write the JSON summary here")
    args = ap.parse_args()

    cfg = load_config(args.config)
    sources: dict[str, list[Path]] = defaultdict(list)
    for s in args.sources:
        cond, _, path = s.partition("=")
        if not path:
            sys.exit(f"expected condition=path, got {s!r}")
        sources[cond].append(Path(path))

    summary = summarise(sources, cfg)
    proj = project(summary, cfg, cfg["run"]["conditions"], args.extra_runs)

    print(f"prices: {cfg['pricing']['source']}")
    print(f"{'condition':<12}{'runs':>6}{'calls':>7}{'in tok':>10}{'out tok':>9}{'skill tok':>11}{'$/run':>10}{'$ seen':>9}")
    for c, s in summary.items():
        if not s["runs"]:
            print(f"{c:<12}{0:>6}   (no runs with usage; {s['skipped_without_usage']} dry-run records skipped)")
            continue
        sk = s["mean_skill_load_tokens_billed"]
        print(f"{c:<12}{s['runs']:>6}{s['mean_calls']:>7.1f}{s['mean_input_tokens']:>10.0f}{s['mean_output_tokens']:>9.0f}"
              f"{(f'{sk:.0f}' if sk is not None else '-'):>11}{s['mean_cost_usd']:>10.4f}{s['observed_cost_usd']:>9.3f}")
        if s["long_prompt_calls"]:
            print(f"  warning: {s['long_prompt_calls']} call(s) above {cfg['pricing']['long_prompt_threshold_tokens']} prompt tokens, billed at the long rates")
    if proj:
        assumed = f" (assumed for {', '.join(proj['assumed_from_highest_mean'])})" if proj["assumed_from_highest_mean"] else ""
        print(f"\nprojection: {proj['runs_per_condition']} held-out runs per condition × {len(proj['per_condition_usd'])} conditions"
              f" + {proj['extra_runs']} extra runs = ${proj['total_usd']:.2f}{assumed}")
        print(f"cap ${proj['cap_usd']}: {'within' if proj['within_cap'] else 'OVER'}")
    if args.out:
        Path(args.out).write_text(json.dumps({"summary": summary, "projection": proj}, indent=2))


if __name__ == "__main__":
    main()
