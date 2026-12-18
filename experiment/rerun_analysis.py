"""Summarise the rerun: a 2x3 grid (format x workflow), on 3B and 7B.

Usage: python rerun_analysis.py results/rerun_3b results/rerun_7b --out results/rerun_analysis.json
Folders may be given as a list of parts (comma-separated) when a run was split. Each pair of
compared conditions differs in one piece only.
"""
import argparse
from decimal import Decimal
import json
from pathlib import Path

from analysis import key, lenient_numeric, paired

CONDS=("bare","bare_format","w1","w2","w1_format","w2_format")
# (baseline, treatment, what differs)
CONTRASTS=[("bare","bare_format","format, no workflow"),
           ("w1","w1_format","format, simple workflow"),
           ("w2","w2_format","format, header workflow"),
           ("bare","w1","simple workflow, no format"),
           ("bare","w2","header workflow, no format"),
           ("bare_format","w1_format","simple workflow, with format"),
           ("bare_format","w2_format","header workflow, with format"),
           ("w1","w2","header vs simple, no format"),
           ("w1_format","w2_format","header vs simple, with format")]


def relaxed(records):
    return [{**r,"correct":lenient_numeric(r["generated_text"])==Decimal(r["gold"])} for r in records]


def load(parts):
    out={}
    for c in CONDS:
        path=next(p/f"{c}.json" for p in parts if (p/f"{c}.json").exists())
        recs=json.loads(path.read_text())["records"]
        out[c]=sorted(recs,key=key)
    return out


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("runs",nargs="+",help="label=folder[,folder...]")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    report={}
    for spec in args.runs:
        label,folders=spec.split("=",1)
        runs=load([Path(f) for f in folders.split(",")])
        table={c:{"valid":sum(r["valid"] for r in rs),"strict":sum(r["correct"] for r in rs),
                  "evidence":sum(r["correct"] and r["grounded"] for r in rs),
                  "relaxed":sum(r["correct"] for r in relaxed(rs)),"n":len(rs)} for c,rs in runs.items()}
        contrasts=[{"baseline":a,"treatment":b,"differs":why,
                    "strict":paired(runs[a],runs[b]),"relaxed":paired(relaxed(runs[a]),relaxed(runs[b]))}
                   for a,b,why in CONTRASTS]
        report[label]={"counts":table,"contrasts":contrasts}
        print(label)
        for c,v in table.items():
            print(f"  {c:12s} valid {v['valid']:2d}  strict {v['strict']:2d}  evidence {v['evidence']:2d}  relaxed {v['relaxed']:2d}")
        for x in contrasts:
            s,r=x["strict"],x["relaxed"]
            print(f"  {x['treatment']:10s} - {x['baseline']:11s} strict {100*s['mean_difference']:+5.1f} "
                  f"[{100*s['CI95'][0]:+.1f},{100*s['CI95'][1]:+.1f}]  relaxed {100*r['mean_difference']:+5.1f} "
                  f"[{100*r['CI95'][0]:+.1f},{100*r['CI95'][1]:+.1f}]  ({x['differs']})")
    args.out.write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    main()
