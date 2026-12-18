"""Post-hoc model-size comparison: the same 30 held-out queries and five conditions on Qwen2.5-3B and -7B.

Strict-exact contrasts use analysis.paired; relaxed-numeric contrasts use the same paper-clustered
percentile bootstrap (12,000 resamples, seed 29) on the formatting-relaxed check.
  python3 model_size_analysis.py --out results/model_size_analysis.json
"""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import random

from analysis import key, lenient_numeric, paired

HERE=Path(__file__).resolve().parent
RUNS={"3B":{"bare":"heldout/bare.json","bare_format":"ablation_format/bare_format.json",
            "v2_workflow_only":"ablation_workflow/v2_workflow_only.json","v1":"heldout/v1.json","v2":"heldout/v2.json"},
      "7B":{c:f"heldout_7b/{c}.json" for c in ("bare","bare_format","v2_workflow_only","v1","v2")}}
CONTRASTS=[("bare","bare_format"),("bare","v1"),("bare","v2"),("bare_format","v1"),("bare_format","v2"),
           ("bare_format","v2_workflow_only"),("v1","v2")]


def relaxed(r):
    return lenient_numeric(r["generated_text"])==Decimal(r["gold"])


def relaxed_paired(a,b,n=12000,seed=29):
    a={key(r):r for r in a}; b={key(r):r for r in b}
    assert a.keys()==b.keys()
    keys=sorted(a); papers=sorted({k[0] for k in keys}); by={p:[k for k in keys if k[0]==p] for p in papers}
    rng=random.Random(seed); diffs=[]
    for _ in range(n):
        sample=[k for p in (rng.choice(papers) for _ in papers) for k in by[p]]
        diffs.append(sum(relaxed(b[k])-relaxed(a[k]) for k in sample)/len(sample))
    diffs.sort()
    return {"mean_difference":sum(relaxed(b[k])-relaxed(a[k]) for k in keys)/len(keys),
            "CI95":[diffs[int(.025*n)],diffs[int(.975*n)-1]],
            "fixed":sum(relaxed(b[k]) and not relaxed(a[k]) for k in keys),
            "regressed":sum(relaxed(a[k]) and not relaxed(b[k]) for k in keys)}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    result={}
    for size,files in RUNS.items():
        recs={c:json.loads((HERE/"results"/f).read_text())["records"] for c,f in files.items()}
        result[size]={"counts":{c:{"valid":sum(r["valid"] for r in rs),"strict_exact":sum(r["correct"] for r in rs),
                                    "relaxed_numeric":sum(relaxed(r) for r in rs)} for c,rs in recs.items()},
                      "strict_contrasts":{f"{b}_minus_{a}":paired(recs[a],recs[b]) for a,b in CONTRASTS},
                      "relaxed_contrasts":{f"{b}_minus_{a}":relaxed_paired(recs[a],recs[b]) for a,b in CONTRASTS}}
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2); f.write("\n")
    for size,r in result.items():
        print(size,r["counts"])


if __name__=="__main__":
    main()
