"""Un-blind the human ratings, adjudicate them, and report agreement and per-condition success.

Krippendorff's alpha (ordinal) is computed here from the coincidence matrix rather than taken
from a package, so scoring needs nothing beyond the standard library. `--self-test` checks the
implementation against Krippendorff's own worked example.

Ratings arrive as one CSV per rater with the columns `make_sheets.py` wrote; only `item_id` and
`score_0_1_2` are required, and rows left blank are reported as missing rather than guessed.
"""
import argparse
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path

LEVELS=(0,1,2)


def coincidence(by_unit):
    """o[c][k] over units rated at least twice, in Krippendorff's usual normalisation."""
    o=defaultdict(float)
    for values in by_unit.values():
        if len(values)<2:
            continue
        counts=Counter(values)
        for c in counts:
            for k in counts:
                pairs=counts[c]*(counts[c]-1) if c==k else counts[c]*counts[k]
                o[(c,k)]+=pairs/(len(values)-1)
    return o


def alpha_ordinal(by_unit):
    o=coincidence(by_unit)
    if not o:
        return float("nan")
    levels=sorted({c for c,_ in o})
    n={c:sum(o[(c,k)] for k in levels) for c in levels}
    total=sum(n.values())
    if total<=1:
        return float("nan")

    def delta2(c,k):
        lo,hi=sorted((levels.index(c),levels.index(k)))
        between=sum(n[levels[g]] for g in range(lo,hi+1))
        return (between-(n[c]+n[k])/2)**2

    observed=expected=0.0
    for i,c in enumerate(levels):
        for k in levels[i+1:]:
            d=delta2(c,k)
            observed+=o[(c,k)]*d
            expected+=n[c]*n[k]*d/(total-1)
    return float("nan") if expected==0 else 1-observed/expected


def self_test():
    """Krippendorff's worked ordinal example: 12 units, 4 observers, alpha = 0.8154.

    The `krippendorff` package returns 0.8154 on the same matrix, so this implementation agrees
    with it to four decimal places and that package is not a dependency of this directory.
    """
    a=[1,2,3,3,2,1,4,1,2,None,None,None]
    b=[1,2,3,3,2,2,4,1,2,5,None,3]
    c=[None,3,3,3,2,3,4,2,2,5,1,None]
    d=[1,2,3,3,2,4,4,1,2,5,1,None]
    by_unit={i:[v for v in col if v is not None] for i,col in enumerate(zip(a,b,c,d))}
    got=alpha_ordinal(by_unit)
    print(f"ordinal alpha on Krippendorff's example: {got:.4f} (reference 0.8154)")
    assert abs(got-0.8154)<0.0005, got
    print("self-test passed")


def flag(row,name):
    raw=(row.get(name) or "").strip().lower()
    return {"1":True,"0":False,"y":True,"n":False}.get(raw[:1]) if raw else None


def read(path):
    rows={}
    with path.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            raw=(row.get("success_0_1_2") or "").strip()
            rows[row["item_id"]]={"score":int(raw) if raw.isdigit() else None,
                                  "machine_readable":flag(row,"machine_readable_0_1"),
                                  "unsupported":flag(row,"unsupported_0_1")}
    return rows


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--self-test",action="store_true")
    cli.add_argument("--sheets",type=Path,help="directory holding key.json and the filled CSVs")
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    if args.self_test:
        return self_test()
    if not (args.sheets and args.out):
        raise SystemExit("--sheets and --out are required unless --self-test is given")

    key=json.loads((args.sheets/"key.json").read_text())
    ratings={p.stem.split("_")[1]:read(p) for p in sorted(args.sheets.glob("rater_?.csv"))}
    items=sorted(key["items"])

    by_unit={i:[r[i]["score"] for r in ratings.values()
                if i in r and r[i]["score"] is not None] for i in items}
    missing=[i for i in items if len(by_unit[i])<len(ratings)]
    if any(not v for v in by_unit.values()):
        raise SystemExit(f"{sum(not v for v in by_unit.values())} items have no rating at all.")

    def adjudicate(values):
        counts=Counter(values).most_common()
        return counts[0][0] if len(counts)==1 or counts[0][1]>counts[1][1] else None

    final={i:adjudicate(by_unit[i]) for i in items}
    unresolved=[i for i,v in final.items() if v is None]

    def majority_flag(i,name):
        votes=[r[i][name] for r in ratings.values() if i in r and r[i][name] is not None]
        return sum(votes)*2>len(votes) if votes else None

    per_condition=defaultdict(lambda:{"n":0,"score_2":0,"score_1":0,"score_0":0,
                                      "unresolved":0,"machine_readable":0,"unsupported_evidence":0,
                                      "scorer_exact":0,"scorer_valid":0,
                                      "answerable":0,"success_on_answerable":0})
    for i in items:
        meta=key["items"][i]
        bucket=per_condition[meta["condition"]]
        bucket["n"]+=1
        bucket["scorer_exact"]+=bool(meta["scorer_exact"])
        bucket["scorer_valid"]+=bool(meta["scorer_valid"])
        bucket["machine_readable"]+=bool(majority_flag(i,"machine_readable"))
        bucket["unsupported_evidence"]+=bool(majority_flag(i,"unsupported"))
        answerable=meta.get("gold_in_excerpt")
        bucket["answerable"]+=bool(answerable)
        if final[i] is None:
            bucket["unresolved"]+=1
        else:
            bucket[f"score_{final[i]}"]+=1
            if answerable and final[i]==2:
                bucket["success_on_answerable"]+=1
    for bucket in per_condition.values():
        decided=bucket["n"]-bucket["unresolved"]
        bucket["mean_score"]=(round(sum(level*bucket[f"score_{level}"] for level in LEVELS)/decided,3)
                              if decided else None)
        bucket["full_success_rate"]=round(bucket["score_2"]/decided,3) if decided else None

    result={"raters":sorted(ratings),"items":len(items),
            "krippendorff_alpha_ordinal":round(alpha_ordinal(by_unit),4),
            "alpha_gate":0.667,
            "gate_passed":alpha_ordinal(by_unit)>=0.667,
            "items_missing_a_rating":missing,
            "items_with_no_majority":unresolved,
            "by_condition":{c:dict(v) for c,v in sorted(per_condition.items())}}
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
