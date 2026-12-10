"""Run with: .venv/bin/python eval/tests/test_eval.py"""

import copy
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent
sys.path.insert(0, str(EVAL))
import agreement  # noqa: E402
import score  # noqa: E402

FIX = HERE / "fixtures"
PID = "2611.00001v1"
GOLD = json.loads((FIX / "gold" / f"{PID}.json").read_text())
TEXT = (FIX / "text" / f"{PID}.txt").read_text()


def scored(pred):
    raw = pred if isinstance(pred, str) else json.dumps(pred)
    r = score.score_paper(raw, GOLD, TEXT)
    return r, score.micro([r["counts"]])


def test_perfect_match():
    r, (p, rc, f) = scored(GOLD)
    assert (p, rc, f) == (1.0, 1.0, 1.0)
    assert r["schema_valid"] and r["strict_json"]
    assert r["exact_grounded"] == 2 and r["ungrounded_values"] == []


def test_fenced_output_is_schema_valid_but_not_strict():
    r, (_, _, f) = scored("```json\n" + json.dumps(GOLD) + "\n```")
    assert r["schema_valid"] and not r["strict_json"] and f == 1.0


def test_partial_match():
    pred = copy.deepcopy(GOLD)
    pred["rows"] = pred["rows"][:1]                 # xView row missing
    pred["rows"][0]["baseline"] = "RetinaNet"       # wrong (not the strongest) baseline
    pred["rows"][0]["dataset"] = "DOTA v2"          # punctuation differs, still matches
    r, (p, rc, f) = scored(pred)
    c = r["counts"]
    assert c["row"]["tp"] == 1 and c["baseline"]["tp"] == 0 and c["value"]["tp"] == 1
    assert 0 < f < 1 and p > rc                     # fewer predictions, mostly right
    assert r["exact_grounded"] == 1                 # 1 of 2 gold rows


def test_fabricated_number():
    pred = copy.deepcopy(GOLD)
    pred["rows"][0]["value"] = "59.1"               # appears nowhere in the paper
    r, _ = scored(pred)
    assert r["ungrounded_values"] == ["59.1"]
    assert r["counts"]["value"]["tp"] == 1
    assert r["exact_grounded"] == 1


def test_baseline_value_is_wrong_but_grounded():
    pred = copy.deepcopy(GOLD)
    pred["rows"][0]["value"] = "55.8"               # the baseline's number: in the text, but wrong
    r, _ = scored(pred)
    assert r["ungrounded_values"] == [] and r["counts"]["value"]["tp"] == 1 and r["exact_grounded"] == 1


def test_invalid_json():
    r, (p, rc, f) = scored("Here is the matrix: | DOTA-v2 | 58.4 |")
    assert not r["parsed"] and not r["schema_valid"] and f == 0.0
    r2, _ = scored('{"paper_id": "x", "task": "t", "rows": "not a list"}')
    assert r2["parsed"] and not r2["schema_valid"]


def test_condition_aggregation_and_missing_output():
    golds = {p.stem: json.loads(p.read_text()) for p in (FIX / "gold").glob("*.json")}
    texts = {p.stem: p.read_text() for p in (FIX / "text").glob("*.txt")}
    preds = {(PID, 0): json.dumps(GOLD), (PID, 1): json.dumps(GOLD)}   # second paper has no output
    agg, recs = score.score_condition(preds, golds, texts)
    assert agg["n_records"] == 4 and agg["missing_outputs"] == 2
    assert agg["schema_valid_rate"] == 0.5
    assert math.isclose(agg["numeric_exact_match"], 0.5)


def test_cli_runs_on_trace_file():
    with tempfile.TemporaryDirectory() as d:
        trace = Path(d) / "bare.jsonl"
        trace.write_text(json.dumps({"paper_id": PID, "seed": 0, "raw_output": json.dumps(GOLD)}) + "\n")
        out = Path(d) / "res.json"
        p = subprocess.run([sys.executable, EVAL / "score.py", f"bare={trace}", "--gold-dir", FIX / "gold",
                            "--text-dir", FIX / "text", "--out", out], capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        assert "bare" in p.stdout and json.loads(out.read_text())["bare"]["aggregate"]["n_records"] == 2


def test_name_match_spacing_and_distinct_benchmarks():
    assert score.name_match("COCO val2017", "COCO val 2017")
    assert score.name_match("ImageNet-1K", "ImageNet 1K")
    assert not score.name_match("ImageNet", "ImageNet-A")


def test_spacing_variant_still_pairs_rows():
    pred = copy.deepcopy(GOLD)
    pred["rows"][0]["dataset"] = pred["rows"][0]["dataset"].replace("-", "")   # DOTA-v2 -> DOTAv2
    r, (_, _, f) = scored(pred)
    assert r["counts"]["row"]["tp"] == 2 and f == 1.0


def test_headline_excludes_free_text():
    pred = copy.deepcopy(GOLD)
    pred["task"] = "Something unrelated entirely"
    pred["limitations"] = ["another unrelated sentence"]
    golds = {PID: GOLD}
    agg, _ = score.score_condition({(PID, 0): json.dumps(pred)}, golds, {})
    assert agg["headline_micro"]["f1"] == 1.0
    assert agg["secondary_f1"]["task"] == 0.0 and agg["secondary_f1"]["limitation"] == 0.0
    assert agg["all_fields_micro"]["f1"] < 1.0


def write_dir(d, entries):
    d.mkdir()
    for e in entries:
        (d / f"{e['paper_id']}.json").write_text(json.dumps(e))
    return d


def test_annotators_agree_and_disagree():
    golds = [json.loads(p.read_text()) for p in sorted((FIX / "gold").glob("*.json"))]
    diff = copy.deepcopy(golds)
    diff[0]["rows"][0]["baseline"] = "RetinaNet"
    diff[0]["rows"][1]["value"] = "33.0"
    diff[1]["rows"][0]["baseline"] = "BM25"
    diff[1]["rows"][1]["value"] = "44.1"
    with tempfile.TemporaryDirectory() as d:
        a = write_dir(Path(d) / "a", golds)
        same = write_dir(Path(d) / "same", golds)
        other = write_dir(Path(d) / "other", diff)
        r_same = agreement.compare(agreement.load_dir(a), agreement.load_dir(same))
        r_diff = agreement.compare(agreement.load_dir(a), agreement.load_dir(other))
        assert math.isclose(r_same["alpha_pooled"], 1.0) and r_same["row_f1"] == 1.0
        assert r_diff["alpha_pooled"] < 0.667 and r_diff["row_f1"] == 1.0
        cli = [sys.executable, EVAL / "agreement.py"]
        assert subprocess.run(cli + [a, same], capture_output=True).returncode == 0
        assert subprocess.run(cli + [a, other], capture_output=True).returncode == 1


def test_row_f1_gate_fails_while_alpha_passes():
    golds = [json.loads(p.read_text()) for p in sorted((FIX / "gold").glob("*.json"))]
    fewer = copy.deepcopy(golds)
    for g in fewer:
        g["rows"] = g["rows"][:1]          # B finds only one row per paper, and agrees on it
    with tempfile.TemporaryDirectory() as d:
        a = write_dir(Path(d) / "a", golds)
        b = write_dir(Path(d) / "b", fewer)
        res = agreement.compare(agreement.load_dir(a), agreement.load_dir(b))
        assert math.isclose(res["alpha_pooled"], 1.0) and res["row_f1"] < 0.8
        assert not agreement.gate_passes(res, 0.667, 0.8)
        assert subprocess.run([sys.executable, EVAL / "agreement.py", a, b], capture_output=True).returncode == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
