"""Pair the frozen held-out run against the oracle-retrieval run, condition by condition.

`analysis.py` pairs probes on a key that includes the page number, because within one
corpus the page is part of a probe's identity. The oracle run deliberately moves the
page on 8 of the 30 probes, so the two runs are paired here on the probe's question
instead -- paper, table and query labels -- which the oracle does not touch.

The reported difference for a condition is the share of held-out probes it gets right
only once the correct page is supplied: that condition's retrieval loss.
"""
import argparse
import json
from pathlib import Path

from analysis import cases, paired

QUESTION=lambda row:(row["paper_id"],row["table"],tuple(row["query"].items()))


def order(records):
    assert len({QUESTION(r) for r in records})==len(records), "question key is not unique"
    return sorted(records,key=QUESTION)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--frozen",type=Path,required=True,nargs="+",
                     help="run directories holding the frozen-input results; each condition is read from the first that has it")
    cli.add_argument("--oracle",type=Path,required=True,help="results/oracle")
    cli.add_argument("--conditions",nargs="+",required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()

    def frozen_path(cond):
        for directory in args.frozen:
            if (path:=directory/f"{cond}.json").exists():
                return path
        raise SystemExit(f"No {cond}.json in {[str(d) for d in args.frozen]}")

    conditions,contrasts={},{}
    for cond in args.conditions:
        before=order(json.loads(frozen_path(cond).read_text())["records"])
        after=order(json.loads((args.oracle/f"{cond}.json").read_text())["records"])
        conditions[cond]={
            "frozen":{"valid":sum(r["valid"] for r in before),"exact":sum(r["correct"] for r in before),
                      "gold_literal_in_excerpt":sum(r["gold_present_in_excerpt"] for r in before),
                      "failures":cases(before)},
            "oracle":{"valid":sum(r["valid"] for r in after),"exact":sum(r["correct"] for r in after),
                      "gold_literal_in_excerpt":sum(r["gold_present_in_excerpt"] for r in after),
                      "failures":cases(after)},
            "repaired_probes":[{"paper":b["paper_id"],"table":b["table"],
                                "frozen_page":b["page"],"oracle_page":a["page"],
                                "frozen_correct":b["correct"],"oracle_correct":a["correct"]}
                               for b,a in zip(before,after,strict=True) if b["page"]!=a["page"]],
        }
        contrasts[f"{cond}_oracle_minus_frozen"]=paired(before,after,keyfn=QUESTION)
    result={"pairing":"paper + table + query labels (page excluded; the oracle moves it)",
            "conditions":conditions,"paired":contrasts}
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result["paired"],indent=2))


if __name__=="__main__":
    main()
