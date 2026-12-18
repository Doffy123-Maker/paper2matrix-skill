"""Score the agent-loading demo with the study's own scorer, plus the loading observations.

The strict check is identical to `evaluate.py`'s: the whole response must be raw JSON with the
two required keys and line IDs that exist in the excerpt. The relaxed check is `analysis.py`'s
`lenient_numeric`, extended to accept a JSON object followed by prose, which is the failure mode
this host shows and the mlx harness never could (it had a 120-token cap).

Nothing here is pooled with the three-condition table: different model, different harness, n = 10.
"""
import argparse
import json
from decimal import Decimal
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from evaluate import decode, number
from analysis import lenient_numeric

OBJECT=re.compile(r"\{[^{}]*\"value\"[^{}]*\}",re.S)


def json_anywhere(text):
    """The structured answer wherever it appears: alone, fenced, or buried in prose.

    This host is not under a 120-token cap, so it routinely emits the object and then keeps
    explaining, or wraps it in a fence after a paragraph of prose. The strict check below still
    requires the whole response to be the object, as `evaluate.py` does; this one asks only
    whether a machine could find the answer at all.
    """
    for match in OBJECT.finditer(text):
        value=lenient_numeric(match[0])
        if value is not None:
            return value
    return lenient_numeric(text)


def stated(text,gold):
    """Weakest diagnostic: the correct number appears somewhere in the response prose.

    A response naming many numbers can match by luck, so this is read as an upper bound on
    "did the model find it", never as task success.
    """
    return any(number(m[0])==gold for m in re.finditer(
        r"(?<![\w.])[-+\u2212]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
        r"(?:[eE][-+]?\d+)?%?(?![\w.%])",text))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs",type=Path,required=True)
    cli.add_argument("--corpus",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()

    rows={r["probe_id"]:r for r in json.loads((args.corpus/"test.json").read_text())}
    records=json.loads(args.runs.read_text())
    for r in records:
        r.setdefault("condition","v2")
    # A run that made no tool call, cost nothing and came back with a usage-limit notice never
    # reached the model. Those are failures of the account, not results, and are excluded from
    # every count; the number excluded is reported so a partial run is never read as a score.
    failed=[r for r in records if not r["cost_usd"] and not r["tool_calls"]
            and re.search(r"limit|rate.?limit|overloaded",r["final_text"],re.I)]
    for r in failed:
        r["failed"]=True
    records=[r for r in records if not r.get("failed")]
    scored=[]
    for r in records:
        if r["kind"]!="matched":
            continue
        row=rows[r["id"]]
        source={l["id"]:l["text"] for l in row["lines"]}
        gold=Decimal(row["gold"])
        valid,value,ids,grounded=decode(r["final_text"],source)
        relaxed=json_anywhere(r["final_text"])
        answerable=any(gold in {number(m[0]) for m in re.finditer(
            r"(?<![\w.])[-+−]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?%?(?![\w.%])",
            t)} for t in source.values())
        scored.append({"id":r["id"],"condition":r["condition"],"gold":str(gold),
            "answerable_from_excerpt":answerable,
            "skill_loaded":r["skill_loaded"],"ran_bundled_checker":r["ran_bundled_checker"],
            "tool_calls":r["tool_calls"],"strict_valid":valid,"strict_exact":number(value)==gold,
            "relaxed_value":str(relaxed) if relaxed is not None else None,
            "relaxed_exact":relaxed==gold,
            "stated_gold_in_response":stated(r["final_text"],gold),
            "abstained":relaxed is None and "null" in r["final_text"][:40],
            "cost_usd":r["cost_usd"],"seconds":r["seconds"]})

    def answers(subset):
        answerable=[s for s in subset if s["answerable_from_excerpt"]]
        unanswerable=[s for s in subset if not s["answerable_from_excerpt"]]
        return {"n":len(subset),
          "strict_valid":sum(s["strict_valid"] for s in subset),
          "strict_exact":sum(s["strict_exact"] for s in subset),
          "relaxed_exact":sum(s["relaxed_exact"] for s in subset),
          "stated_gold_in_response":sum(s["stated_gold_in_response"] for s in subset),
          "answerable":{"n":len(answerable),"relaxed_exact":sum(s["relaxed_exact"] for s in answerable),
            "stated_gold_in_response":sum(s["stated_gold_in_response"] for s in answerable)},
          "unanswerable":{"n":len(unanswerable),
            "correctly_abstained_or_reported_missing":sum(not s["relaxed_exact"] and not s["strict_exact"]
              and (s["abstained"] or s["relaxed_value"] is None) for s in unanswerable)},
          "cost_usd":round(sum(s["cost_usd"] or 0 for s in subset),4),
          "mean_seconds":round(sum(s["seconds"] for s in subset)/max(1,len(subset)),2)}

    order=sorted({r["condition"] for r in records},key=("bare","format_only","final","v1","v2").index)
    summary={
      "loading":{c:{k:{"n":len(v),"skill_loaded":sum(x["skill_loaded"] for x in v),
                       "ran_bundled_checker":sum(x["ran_bundled_checker"] for x in v)}
                    for k in sorted({r["kind"] for r in records})
                    if (v:=[r for r in records if r["condition"]==c and r["kind"]==k])}
                 for c in order},
      "answers_on_matched":{c:answers([s for s in scored if s["condition"]==c]) for c in order},
      "total_cost_usd":round(sum(r["cost_usd"] or 0 for r in records),4),
      "excluded_failed_runs":{c:sum(r["condition"]==c for r in failed) for c in order} if failed else {}}
    args.out.write_text(json.dumps({"summary":summary,"matched":scored},ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
