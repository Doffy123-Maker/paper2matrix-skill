"""Final test on the extension split: Bare, Format only, W1 + format and the final skill (R5 + format).

Usage: python test_analysis.py results/test_7b --out results/test_7b/analysis.json
"""
import argparse, json
from decimal import Decimal
from pathlib import Path
from analysis import key, lenient_numeric, paired

CONDS=("bare","bare_format","w1_format","r5_format")
CONTRASTS=[("bare","r5_format"),("bare_format","r5_format"),("w1_format","r5_format"),
           ("bare","bare_format"),("bare_format","w1_format")]
def rel(r): v=lenient_numeric(r["generated_text"]); return v is not None and v==Decimal(r["gold"])
cli=argparse.ArgumentParser(); cli.add_argument("folder",type=Path); cli.add_argument("--out",type=Path,required=True)
a=cli.parse_args()
runs={c:sorted(json.loads((a.folder/f"{c}.json").read_text())["records"],key=key) for c in CONDS}
rx={c:[{**r,"correct":rel(r)} for r in rs] for c,rs in runs.items()}
out={"counts":{},"contrasts":[]}
for c,rs in runs.items():
    out["counts"][c]=dict(n=len(rs),valid=sum(r["valid"] for r in rs),strict=sum(r["correct"] for r in rs),
        relaxed=sum(rel(r) for r in rs),wrong_number=sum(lenient_numeric(r["generated_text"]) is not None and not rel(r) for r in rs),
        on_page=sum(r["gold_present_in_excerpt"] for r in rs))
    print(c,out["counts"][c])
for x,y in CONTRASTS:
    s,r=paired(runs[x],runs[y]),paired(rx[x],rx[y])
    out["contrasts"].append({"baseline":x,"treatment":y,"strict":s,"relaxed":r})
    print(f"{y:11s} - {x:11s} strict {100*s['mean_difference']:+5.1f} [{100*s['CI95'][0]:+.1f},{100*s['CI95'][1]:+.1f}] f{s['fixed']}/r{s['regressed']}"
          f" | relaxed {100*r['mean_difference']:+5.1f} [{100*r['CI95'][0]:+.1f},{100*r['CI95'][1]:+.1f}] f{r['fixed']}/r{r['regressed']}")
a.out.write_text(json.dumps(out,indent=2)+"\n")
