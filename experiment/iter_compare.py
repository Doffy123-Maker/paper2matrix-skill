"""Compare one iteration round with the previous best on the training queries.

Usage: python iter_compare.py <base.json> <round.json>
Prints valid / strict / relaxed / wrong-number counts, the paired bootstrap of strict and
relaxed correctness, and every query whose answer changed.
"""
import json, sys
from decimal import Decimal
from analysis import key, lenient_numeric, paired

def load(p): return sorted(json.load(open(p))["records"],key=key)
def rel(r): v=lenient_numeric(r["generated_text"]); return v is not None and v==Decimal(r["gold"])
def relaxed(rs): return [{**r,"correct":rel(r)} for r in rs]
def stats(rs):
    wrong=sum(lenient_numeric(r["generated_text"]) is not None and not rel(r) for r in rs)
    return dict(valid=sum(r["valid"] for r in rs),strict=sum(r["correct"] for r in rs),
                relaxed=sum(rel(r) for r in rs),wrong_number=wrong,
                null=sum(r["valid"] and r["prediction"] is None for r in rs))
a,b=load(sys.argv[1]),load(sys.argv[2])
print("base ",stats(a)); print("round",stats(b))
for name,(x,y) in {"strict":(a,b),"relaxed":(relaxed(a),relaxed(b))}.items():
    p=paired(x,y); print(f"{name}: {100*p['mean_difference']:+.1f} pp [{100*p['CI95'][0]:+.1f}, {100*p['CI95'][1]:+.1f}] fixed {p['fixed']} regressed {p['regressed']}")
print("changed answers:")
for i,(x,y) in enumerate(zip(a,b),1):
    if x["generated_text"]!=y["generated_text"]:
        f=lambda r:("✓" if r["correct"] else ("~" if rel(r) else "✗"))+" "+" ".join(r["generated_text"].split())[:70]
        print(f" {i:2d} ref {x['gold']:>6} | base {f(x)}\n    {'':10} round {f(y)}")
