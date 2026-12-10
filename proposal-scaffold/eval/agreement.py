"""Agreement between two people's independent gold annotations of the same papers.

Krippendorff's alpha (nominal) on the attributes of rows both annotators identified, plus
pairwise F1 for the parts where no fixed set of units exists (which rows, task, limitations).
Gold passes only if pooled alpha and row-level F1 both clear their gates in config.yaml.
"""

import argparse
import json
import sys
from pathlib import Path

import krippendorff
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import as_entry, match_rows, match_texts, name_match, norm, prf, to_number, token_f1, TEXT_F1  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def load_dir(d):
    return {p.stem: as_entry(json.loads(p.read_text())) for p in sorted(Path(d).glob("*.json"))}


def nominal_alpha(pairs):
    """pairs: list of (category_a, category_b) strings. Returns alpha, or nan when undefined."""
    if not pairs:
        return float("nan")
    cats = sorted({c for p in pairs for c in p})
    if len(cats) < 2:
        return float("nan")  # undefined: every rating is the same category
    code = {c: i for i, c in enumerate(cats)}
    data = np.array([[code[a] for a, _ in pairs], [code[b] for _, b in pairs]], dtype=float)
    return float(krippendorff.alpha(reliability_data=data, level_of_measurement="nominal"))


def compare(ann_a, ann_b):
    common = sorted(set(ann_a) & set(ann_b))
    baseline_units, value_units = [], []
    row_tp = row_a = row_b = 0
    lim_tp = lim_a = lim_b = 0
    task_f1 = []
    for pid in common:
        a, b = ann_a[pid], ann_b[pid]
        pairs = match_rows(a["rows"], b["rows"])
        row_tp += len(pairs)
        row_a += len(a["rows"])
        row_b += len(b["rows"])
        for i, j in pairs:
            ba, bb = a["rows"][i]["baseline"], b["rows"][j]["baseline"]
            # names that the scorer would count as the same are the same category here too
            baseline_units.append(("b:" + norm(ba), "b:" + norm(ba if name_match(ba, bb) else bb)))
            va, vb = to_number(a["rows"][i]["value"]), to_number(b["rows"][j]["value"])
            value_units.append((f"v:{va}", f"v:{vb}"))
        lim_tp += match_texts(a["limitations"], b["limitations"])
        lim_a += len(a["limitations"])
        lim_b += len(b["limitations"])
        task_f1.append(token_f1(a["task"], b["task"]))
    return {
        "papers": common,
        "only_a": sorted(set(ann_a) - set(ann_b)),
        "only_b": sorted(set(ann_b) - set(ann_a)),
        "alpha_baseline": nominal_alpha(baseline_units),
        "alpha_value": nominal_alpha(value_units),
        "alpha_pooled": nominal_alpha(baseline_units + value_units),
        "n_units": len(baseline_units) + len(value_units),
        "row_f1": prf(row_tp, row_a, row_b)[2],
        "limitation_f1": prf(lim_tp, lim_a, lim_b)[2],
        "task_match_rate": float(np.mean([f >= TEXT_F1 for f in task_f1])) if task_f1 else float("nan"),
    }


def fmt(x):
    return "undefined" if isinstance(x, float) and np.isnan(x) else f"{x:.3f}"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("annotator_a", help="directory of <paper_id>.json gold files from annotator A")
    ap.add_argument("annotator_b", help="directory of <paper_id>.json gold files from annotator B")
    ap.add_argument("--config", default=REPO / "config.yaml")
    args = ap.parse_args()

    sys.path.insert(0, str(REPO / "harness"))
    from run import load_config  # same base/override merging as the harness
    cfg = load_config(args.config)["eval"]
    alpha_gate, row_gate = cfg["alpha_gate"], cfg["row_f1_gate"]
    res = compare(load_dir(args.annotator_a), load_dir(args.annotator_b))
    if res["only_a"] or res["only_b"]:
        print(f"warning: papers annotated by one person only, ignored: A={res['only_a']} B={res['only_b']}", file=sys.stderr)

    print(f"papers annotated by both: {len(res['papers'])}; attribute units: {res['n_units']}")
    print(f"alpha (nominal)  baseline={fmt(res['alpha_baseline'])}  value={fmt(res['alpha_value'])}  pooled={fmt(res['alpha_pooled'])}")
    print(f"pairwise F1      rows={fmt(res['row_f1'])}  limitations={fmt(res['limitation_f1'])}  task match rate={fmt(res['task_match_rate'])}")
    passed = gate_passes(res, alpha_gate, row_gate)
    print(f"gate: pooled alpha >= {alpha_gate} AND row F1 >= {row_gate} -> {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


def gate_passes(res, alpha_gate, row_gate):
    # alpha only sees rows both annotators found; row F1 covers disagreement on which rows exist
    a = res["alpha_pooled"]
    return not np.isnan(a) and a >= alpha_gate and res["row_f1"] >= row_gate


if __name__ == "__main__":
    sys.exit(main())
