"""Score model outputs against gold matrices: field-level P/R/F1, numeric exact match, schema validity."""

import argparse
import json
import math
import re
import statistics
import sys
import unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

import jsonschema

EVAL_DIR = Path(__file__).resolve().parent
SCHEMA = json.loads((EVAL_DIR / "schema.json").read_text())
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)

NAME_JACCARD = 0.5   # names match if normalised token Jaccard is strictly greater than this
TEXT_F1 = 0.5        # free-text fields match if SQuAD-style token F1 is at least this
FIELDS = ["task", "row", "baseline", "value", "limitation"]
HEADLINE_FIELDS = ["row", "baseline", "value"]   # result-extraction fields, as in AxCell / SciREX
SECONDARY_FIELDS = ["task", "limitation"]         # free text, matched by token-overlap threshold
NUMBER_RE = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|[-+]?\.\d+")


# ---------- normalisation ----------

def norm(s):
    s = unicodedata.normalize("NFKC", str(s)).lower()
    return " ".join(re.sub(r"[^0-9a-z]+", " ", s).split())


def tokens(s):
    return norm(s).split()


def jaccard(a, b):
    ta, tb = set(tokens(a)), set(tokens(b))
    if not ta and not tb:
        return 1.0
    return len(ta & tb) / len(ta | tb)


def compact(s):
    return norm(s).replace(" ", "")


def name_match(a, b):
    # compact equality catches spacing/punctuation variants ("COCO val2017" vs "COCO val 2017")
    # that split tokens differently and so fail the Jaccard test
    return compact(a) == compact(b) != "" or jaccard(a, b) > NAME_JACCARD


def token_f1(a, b):
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return float(ta == tb)
    common = sum(min(ta.count(t), tb.count(t)) for t in set(ta))
    if common == 0:
        return 0.0
    p, r = common / len(ta), common / len(tb)
    return 2 * p * r / (p + r)


def to_number(s):
    """First number in a string as a Decimal ('71.3%' -> 71.3, '71.3 ± 0.2' -> 71.3), or None."""
    s = unicodedata.normalize("NFKC", str(s)).replace("−", "-")
    m = NUMBER_RE.search(s)
    if not m:
        return None
    try:
        return Decimal(m.group().replace(",", ""))
    except InvalidOperation:
        return None


def numbers_in(text):
    text = unicodedata.normalize("NFKC", text).replace("−", "-")
    out = set()
    for m in NUMBER_RE.finditer(text):
        try:
            out.add(Decimal(m.group().replace(",", "")))
        except InvalidOperation:
            pass
    return out


# ---------- parsing ----------

def strip_fence(text):
    t = text.strip()
    m = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", t, flags=re.S)
    return m.group(1) if m else t


def parse(raw):
    """Returns (obj_or_None, strict_json, schema_valid).

    strict_json: the raw output is exactly one JSON object.
    schema_valid: after removing a surrounding code fence (the harness's rule), it parses and passes schema.json.
    obj: the most lenient parse (fence removed, else the outermost {...}), used for field scoring.
    """
    raw = raw or ""
    strict = False
    try:
        strict = isinstance(json.loads(raw.strip()), dict)
    except ValueError:
        pass
    obj, valid = None, False
    try:
        obj = json.loads(strip_fence(raw))
        valid = isinstance(obj, dict) and VALIDATOR.is_valid(obj)
    except ValueError:
        i, j = raw.find("{"), raw.rfind("}")
        if 0 <= i < j:
            try:
                obj = json.loads(raw[i:j + 1])
            except ValueError:
                obj = None
    return (obj if isinstance(obj, dict) else None), strict, valid


def as_entry(obj):
    """Defensively read fields from a possibly schema-invalid object."""
    obj = obj or {}
    task = obj.get("task") if isinstance(obj.get("task"), str) else ""
    rows = [r for r in obj.get("rows", []) if isinstance(r, dict)] if isinstance(obj.get("rows"), list) else []
    rows = [{k: str(r.get(k, "")) for k in ("dataset", "baseline", "metric", "value", "evidence")} for r in rows]
    lims = obj.get("limitations", [])
    lims = [str(x) for x in lims if str(x).strip()] if isinstance(lims, list) else []
    return {"task": task, "rows": rows, "limitations": lims}


# ---------- matching ----------

def match_rows(pred_rows, gold_rows):
    """One-to-one greedy matching on dataset AND metric names; returns [(pred_idx, gold_idx)]."""
    cands = []
    for i, p in enumerate(pred_rows):
        for j, g in enumerate(gold_rows):
            if name_match(p["dataset"], g["dataset"]) and name_match(p["metric"], g["metric"]):
                cands.append((jaccard(p["dataset"], g["dataset"]) + jaccard(p["metric"], g["metric"]), i, j))
    pairs, used_p, used_g = [], set(), set()
    for _, i, j in sorted(cands, key=lambda c: (-c[0], c[1], c[2])):
        if i not in used_p and j not in used_g:
            pairs.append((i, j))
            used_p.add(i)
            used_g.add(j)
    return pairs


def match_texts(pred, gold):
    """One-to-one greedy matching of free-text items on token F1 >= TEXT_F1; returns number matched."""
    cands = sorted(((token_f1(p, g), i, j) for i, p in enumerate(pred) for j, g in enumerate(gold)), key=lambda c: (-c[0], c[1], c[2]))
    used_p, used_g, n = set(), set(), 0
    for f, i, j in cands:
        if f >= TEXT_F1 and i not in used_p and j not in used_g:
            used_p.add(i)
            used_g.add(j)
            n += 1
    return n


# ---------- scoring one paper ----------

def score_paper(raw, gold, source_text=None):
    obj, strict, valid = parse(raw)
    pred, gold = as_entry(obj), as_entry(gold)
    pairs = match_rows(pred["rows"], gold["rows"])

    c = {f: {"tp": 0, "pred": 0, "gold": 0} for f in FIELDS}
    c["task"]["pred"] = int(bool(pred["task"].strip()))
    c["task"]["gold"] = int(bool(gold["task"].strip()))
    c["task"]["tp"] = int(c["task"]["pred"] and c["task"]["gold"] and token_f1(pred["task"], gold["task"]) >= TEXT_F1)
    for f in ("row", "baseline", "value"):
        c[f]["pred"], c[f]["gold"] = len(pred["rows"]), len(gold["rows"])
    c["row"]["tp"] = len(pairs)
    c["baseline"]["tp"] = sum(name_match(pred["rows"][i]["baseline"], gold["rows"][j]["baseline"]) for i, j in pairs)
    value_equal = {(i, j) for i, j in pairs
                   if to_number(pred["rows"][i]["value"]) is not None
                   and to_number(pred["rows"][i]["value"]) == to_number(gold["rows"][j]["value"])}
    c["value"]["tp"] = len(value_equal)
    c["limitation"]["pred"], c["limitation"]["gold"] = len(pred["limitations"]), len(gold["limitations"])
    c["limitation"]["tp"] = match_texts(pred["limitations"], gold["limitations"])

    result = {"strict_json": strict, "schema_valid": valid, "parsed": obj is not None, "counts": c,
              "n_pred_rows": len(pred["rows"]), "n_gold_rows": len(gold["rows"])}

    if source_text is not None:
        in_text = numbers_in(source_text)
        grounded = [to_number(r["value"]) in in_text for r in pred["rows"]]
        result["ungrounded_values"] = [r["value"] for r, g in zip(pred["rows"], grounded) if not g]
        result["exact_grounded"] = sum(1 for i, j in value_equal if grounded[i])
        result["gold_values_not_in_text"] = [r["value"] for r in gold["rows"] if to_number(r["value"]) not in in_text]
    return result


def prf(tp, n_pred, n_gold):
    p = tp / n_pred if n_pred else 0.0
    r = tp / n_gold if n_gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def micro(counts_list, fields=HEADLINE_FIELDS):
    tp = sum(c[f]["tp"] for c in counts_list for f in fields)
    npred = sum(c[f]["pred"] for c in counts_list for f in fields)
    ngold = sum(c[f]["gold"] for c in counts_list for f in fields)
    return prf(tp, npred, ngold)


# ---------- loading ----------

def load_predictions(source):
    """Returns {(paper_id, seed): raw_output}. Source is a trace .jsonl file or a directory of <paper_id>.json/.txt files."""
    source = Path(source)
    preds = {}
    if source.is_file():
        for line in source.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("dry_run"):
                continue
            preds[(rec["paper_id"], rec.get("seed", 0))] = rec.get("raw_output") or ""
    else:
        for p in sorted(source.iterdir()):
            if p.suffix in (".json", ".txt"):
                preds[(p.stem, 0)] = p.read_text()
    return preds


def load_texts(text_dir, pdf_dir, paper_ids):
    if text_dir:
        return {pid: (Path(text_dir) / f"{pid}.txt").read_text() for pid in paper_ids if (Path(text_dir) / f"{pid}.txt").exists()}
    if pdf_dir:
        sys.path.insert(0, str(EVAL_DIR.parent / "harness"))
        from run import pdf_to_text  # same extraction the model saw
        return {pid: pdf_to_text(Path(pdf_dir) / f"{pid}.pdf") for pid in paper_ids if (Path(pdf_dir) / f"{pid}.pdf").exists()}
    return {}


# ---------- aggregation ----------

def score_condition(preds, golds, texts):
    seeds = sorted({s for _, s in preds}) or [0]
    records = []
    for seed in seeds:
        for pid, gold in sorted(golds.items()):
            raw = preds.get((pid, seed), "")  # a missing output counts as an empty, invalid one
            r = score_paper(raw, gold, texts.get(pid))
            r.update(paper_id=pid, seed=seed, missing=(pid, seed) not in preds)
            records.append(r)

    counts = [r["counts"] for r in records]
    agg = {"n_records": len(records), "n_papers": len(golds), "seeds": seeds}
    agg["headline_micro"] = dict(zip(("precision", "recall", "f1"), micro(counts)))   # row + baseline + value
    agg["headline_macro_f1"] = statistics.mean(micro([c])[2] for c in counts) if counts else 0.0
    agg["secondary_f1"] = {f: micro(counts, [f])[2] for f in SECONDARY_FIELDS}
    agg["all_fields_micro"] = dict(zip(("precision", "recall", "f1"), micro(counts, FIELDS)))
    agg["per_field"] = {f: dict(zip(("precision", "recall", "f1"), micro(counts, [f]))) for f in FIELDS}
    per_seed = [micro([r["counts"] for r in records if r["seed"] == s])[2] for s in seeds]
    agg["f1_per_seed"] = per_seed
    agg["f1_seed_std"] = statistics.stdev(per_seed) if len(per_seed) > 1 else 0.0
    agg["schema_valid_rate"] = statistics.mean(r["schema_valid"] for r in records)
    agg["strict_json_rate"] = statistics.mean(r["strict_json"] for r in records)
    agg["missing_outputs"] = sum(r["missing"] for r in records)
    with_text = [r for r in records if "exact_grounded" in r]
    if with_text:
        gold_rows = sum(r["n_gold_rows"] for r in with_text)
        pred_rows = sum(r["n_pred_rows"] for r in with_text)
        agg["numeric_exact_match"] = sum(r["exact_grounded"] for r in with_text) / gold_rows if gold_rows else 0.0
        agg["ungrounded_value_rate"] = sum(len(r["ungrounded_values"]) for r in with_text) / pred_rows if pred_rows else 0.0
        agg["papers_with_text"] = len({r["paper_id"] for r in with_text})
    return agg, records


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("conditions", nargs="+", metavar="NAME=SOURCE",
                    help="condition name and a trace .jsonl file or a directory of <paper_id>.json outputs")
    ap.add_argument("--gold-dir", default=EVAL_DIR.parent / "data" / "gold")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--text-dir", help="directory of <paper_id>.txt source texts")
    src.add_argument("--pdf-dir", help="directory of <paper_id>.pdf; text is extracted with the harness's pdf_to_text")
    ap.add_argument("--out", help="write aggregate and per-record results to this JSON file")
    args = ap.parse_args()

    golds = {p.stem: json.loads(p.read_text()) for p in sorted(Path(args.gold_dir).glob("*.json"))}
    if not golds:
        sys.exit(f"no gold files in {args.gold_dir}")
    texts = load_texts(args.text_dir, args.pdf_dir, golds)

    for pid, gold in golds.items():
        if not VALIDATOR.is_valid(gold):
            print(f"warning: gold {pid} does not pass schema.json", file=sys.stderr)
        if pid in texts:
            missing = score_paper(json.dumps(gold), gold, texts[pid])["gold_values_not_in_text"]
            if missing:
                print(f"warning: gold {pid} values not found in source text: {missing}", file=sys.stderr)

    results = {}
    for spec in args.conditions:
        name, _, source = spec.partition("=")
        preds = load_predictions(source)
        extra = sorted({pid for pid, _ in preds} - set(golds))
        if extra:
            print(f"warning: {name}: no gold for {extra}; ignored", file=sys.stderr)
        results[name] = score_condition(preds, golds, texts)

    cols = ["P", "R", "F1", "F1 sd", "num EM", "ungrnd", "schema", "strict", "task F1", "lim F1", "all F1"]
    print("headline = row + baseline + value (micro); task / limitation / all-fields F1 are secondary")
    print(f"{'condition':14}" + "".join(f"{c:>9}" for c in cols))
    for name, (agg, _) in results.items():
        fm = agg["headline_micro"]
        vals = [fm["precision"], fm["recall"], fm["f1"], agg["f1_seed_std"],
                agg.get("numeric_exact_match", math.nan), agg.get("ungrounded_value_rate", math.nan),
                agg["schema_valid_rate"], agg["strict_json_rate"],
                agg["secondary_f1"]["task"], agg["secondary_f1"]["limitation"], agg["all_fields_micro"]["f1"]]
        print(f"{name:14}" + "".join(f"{v:>9.3f}" for v in vals))
    for name, (agg, _) in results.items():
        print(f"\n{name}: per-field F1  " + "  ".join(f"{f}={agg['per_field'][f]['f1']:.3f}" for f in FIELDS)
              + f"  | records={agg['n_records']} missing={agg['missing_outputs']}")

    if args.out:
        Path(args.out).write_text(json.dumps({n: {"aggregate": a, "records": r} for n, (a, r) in results.items()},
                                             indent=2, default=str))


if __name__ == "__main__":
    main()
