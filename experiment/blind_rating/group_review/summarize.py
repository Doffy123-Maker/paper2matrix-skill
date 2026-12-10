"""Summarize final three-member human-reviewed ratings."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    result = {r["item_id"]: r for r in rows}
    assert len(rows) == len(result) == 60, str(path)
    for row in rows:
        assert row["success_0_1_2"] in {"0", "1", "2"}
        assert row["machine_readable_0_1"] in {"0", "1"}
        assert row["unsupported_0_1"] in {"0", "1"}
    return result

def main():
    final = read(HERE / "group_reviewed.csv")
    key = json.loads((HERE.parent / "sheets/key.json").read_text())["items"]
    assert set(final) == set(key)
    conditions = {}
    for condition in ("bare", "v1", "v2"):
        rows = [r for i, r in final.items() if key[i]["condition"] == condition]
        answerable = [r for r in rows if key[r["item_id"]]["gold_in_excerpt"]]
        full = sum(r["success_0_1_2"] == "2" for r in rows)
        answerable_full = sum(r["success_0_1_2"] == "2" for r in answerable)
        conditions[condition] = {
            "n": len(rows),
            "score_0": sum(r["success_0_1_2"] == "0" for r in rows),
            "score_1": sum(r["success_0_1_2"] == "1" for r in rows),
            "score_2": full,
            "full_success_rate": full / len(rows),
            "answerable_n": len(answerable),
            "answerable_full_success": answerable_full,
            "answerable_full_success_rate": answerable_full / len(answerable) if answerable else None,
            "machine_readable": sum(int(r["machine_readable_0_1"]) for r in rows),
            "unsupported": sum(int(r["unsupported_0_1"]) for r in rows),
        }
    summary = {
        "method": "Three-member human blind evaluation and item-by-item group review",
        "final_items": len(final),
        "reviewer_count": 3,
        "group_confirmation": "All 60 responses evaluated and reviewed item by item by the three-member project group, as reported by the group",
        "independent_human_ratings_collected": False,
        "human_alpha_ordinal": None,
        "by_condition": conditions,
    }
    (HERE / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
