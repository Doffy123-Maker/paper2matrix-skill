"""Print one row per query: reference value and what each condition answered.

Usage: python case_table.py <results folder> [--md out.md]
"""
import argparse, json, re
from decimal import Decimal
from pathlib import Path
from analysis import key, lenient_numeric

CONDS=("bare","bare_format","w1","w2","w1_format","w2_format","r5_format")
SHORT={"bare":"Bare","bare_format":"F","w1":"W1","w2":"W2","w1_format":"W1+F","w2_format":"W2+F","r5_format":"Final"}

def shown(r):
    """What the answer says: the parsed value, or a short note on why there is none."""
    v=lenient_numeric(r["generated_text"])
    ok=v is not None and v==Decimal(r["gold"])
    if v is None:
        m=re.search(r'"value"\s*:\s*("?)([^",}\n]*)',r["generated_text"])
        txt=(m.group(2).strip() if m else "?")[:12] or "null"
    else:
        txt=str(v)
    return ("✓" if ok else "✗")+txt+("" if r["valid"] else "*")

cli=argparse.ArgumentParser(); cli.add_argument("folder",type=Path); cli.add_argument("--md",type=Path)
a=cli.parse_args()
runs={c:sorted(json.loads((a.folder/f"{c}.json").read_text())["records"],key=key) for c in CONDS if (a.folder/f"{c}.json").exists()}
lines=["| # | paper | dataset / metric | ref | on page | "+" | ".join(SHORT[c] for c in runs)+" |",
       "|"+"---|"*(5+len(runs))]
for i,rows in enumerate(zip(*runs.values()),1):
    r=rows[0]; q=r["query"]
    lines.append(f"| {i} | {r['paper_id']} | {q['Test-Dataset'][:28]} / {q['Metric'][:18]} | {r['gold']} | "
                 f"{'yes' if r['gold_present_in_excerpt'] else 'no'} | "+" | ".join(shown(x) for x in rows)+" |")
out="\n".join(lines)
print(out)
if a.md: a.md.write_text("✓ correct number, ✗ wrong or none, * not valid JSON. 'on page' says whether the reference number appears on the supplied page.\n\n"+out+"\n")
