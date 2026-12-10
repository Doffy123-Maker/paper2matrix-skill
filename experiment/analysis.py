"""Score failure categories and paper-cluster bootstrap contrasts between conditions."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import json
from pathlib import Path
import random
import re

from evaluate import number, write

CONDS=("bare","v1","v2")
FENCE=re.compile(r"\A\x60{3}(?:json)?\s*(.*?)\s*\x60{3}\Z",re.S|re.I)


def lenient_numeric(text):
    """Secondary diagnostic ignoring fences, footnotes and evidence formatting."""
    match=FENCE.fullmatch(text.strip())
    payload=match[1] if match else text
    try:
        answer=json.loads(payload)
    except (ValueError,TypeError):
        return None
    value=answer.get("value") if isinstance(answer,dict) else None
    return number(re.sub(r"[\s*∗†‡]+$","",value)) if isinstance(value,str) else None


def key(row):
    return (row["paper_id"],row["page"],row["table"],tuple(row["query"].items()))


def cases(records):
    by_failure=Counter()
    for row in records:
        if not row["valid"]:
            by_failure["invalid_output"]+=1
        elif row["prediction"] is None:
            by_failure["abstention"]+=1
        elif row["correct"]:
            by_failure["exact_grounded" if row["grounded"] else "exact_ungrounded"]+=1
        else:
            by_failure["wrong_grounded" if row["grounded"] else "wrong_ungrounded"]+=1
    return dict(by_failure)


def paired(a,b,bootstrap=12000,keyfn=key):
    by_paper=defaultdict(list)
    for old,new in zip(a,b,strict=True):
        assert keyfn(old)==keyfn(new)
        by_paper[old["paper_id"]].append(int(new["correct"])-int(old["correct"]))
    grouped=[(sum(values),len(values)) for values in by_paper.values()]
    random_gen=random.Random(29)
    diffs=[]
    for _ in range(bootstrap):
        draws=random_gen.choices(grouped,k=len(grouped))
        diffs.append(sum(x for x,n in draws)/sum(n for x,n in draws))
    diffs.sort()
    return {"papers":len(grouped),"mean_difference":sum(x for x,n in grouped)/len(a),
            "CI95":[diffs[int(.025*bootstrap)],diffs[int(.975*bootstrap)-1]],
            "fixed":sum(not x["correct"] and y["correct"] for x,y in zip(a,b,strict=True)),
            "regressed":sum(x["correct"] and not y["correct"] for x,y in zip(a,b,strict=True))}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs",type=Path,required=True,nargs="+",
                     help="one or more run directories; each condition is read from the first that has it")
    cli.add_argument("--conditions",nargs="+",default=list(CONDS),
                     help="conditions to score; the first is the reference for paired contrasts")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()

    def load(cond):
        for directory in args.runs:
            path=directory/f"{cond}.json"
            if path.exists():
                return json.loads(path.read_text())
        raise SystemExit(f"No {cond}.json in {[str(d) for d in args.runs]}")

    groups={cond:load(cond) for cond in args.conditions}
    summaries={}
    for cond,payload in groups.items():
        records=payload["records"]
        count=sum(lenient_numeric(row["generated_text"])==Decimal(row["gold"]) for row in records)
        summaries[cond]={**payload["summary"],"diagnostic_numeric_exact":count,
            "failures":cases(records),"by_locator":{}}
        for locator in sorted({r["locator"] for r in records}):
            subset=[r for r in records if r["locator"]==locator]
            summaries[cond]["by_locator"][locator]={"n":len(subset),"exact":sum(r["correct"] for r in subset)}
    if args.conditions==list(CONDS):
        contrasts={
            "v1_minus_bare":paired(groups["bare"]["records"],groups["v1"]["records"]),
            "v2_minus_bare":paired(groups["bare"]["records"],groups["v2"]["records"]),
            "v2_minus_v1":paired(groups["v1"]["records"],groups["v2"]["records"]),
        }
    else:
        reference=args.conditions[0]
        contrasts={f"{cond}_minus_{reference}":paired(groups[reference]["records"],groups[cond]["records"])
                   for cond in args.conditions[1:]}
    result={"conditions":summaries,"paired":contrasts}
    write(args.out,result)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
