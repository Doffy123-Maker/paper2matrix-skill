"""Poster-session demo: one held-out query, the pinned model, live, under several conditions.

It reuses experiment/evaluate.py unchanged: the same system prompts, the same question builder,
the same greedy one-call budget and the same validator, so what the audience sees is the study's
own call, not a re-implementation. The page excerpts come from the frozen held-out inputs that
blind_rating/ stored for 20 probes, so no PDF download or corpus rebuild is needed.

  python3 writeup/live_demo.py                 # success case, then failure case, live
  python3 writeup/live_demo.py --case failure  # one case
  python3 writeup/live_demo.py --replay        # no model: the responses recorded in the study
  python3 writeup/live_demo.py --list          # the 20 probes available
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
EXP=ROOT/"experiment"
sys.path.insert(0,str(EXP))
import evaluate as ev  # noqa: E402

SHEETS=EXP/"blind_rating"/"sheets"
RECORDED={"bare":"heldout/bare.json","v1":"heldout/v1.json","v2":"heldout/v2.json",
          "bare_format":"ablation_format/bare_format.json",
          "v2_workflow_only":"ablation_workflow/v2_workflow_only.json"}
NAMES={"bare":"bare model","bare_format":"bare + one format sentence","v1":"skill v1",
       "v2":"skill v2","v2_workflow_only":"skill v2, workflow only"}
SHOWCASE={"success":("2002.03184","2","43.2"),"failure":("2008.07772","1","43.8")}
STORY={"success":"the bare model finds the right number but wraps it in a form a program rejects",
       "failure":"a perfectly formatted answer that is simply the wrong cell"}

TTY=sys.stdout.isatty()
def paint(code,text): return f"\033[{code}m{text}\033[0m" if TTY else text
GREEN=lambda t: paint("1;32",t); RED=lambda t: paint("1;31",t); DIM=lambda t: paint("2",t)
BOLD=lambda t: paint("1",t); CYAN=lambda t: paint("1;36",t); YELLOW=lambda t: paint("1;33",t)


def recorded():
    out={}
    for cond,path in RECORDED.items():
        for r in json.loads((EXP/"results"/path).read_text())["records"]:
            out[(cond,r["paper_id"],r["table"] or "",r["gold"])]=r
    return out


def cases():
    """The 20 probes whose frozen excerpt is stored in the repository, keyed by (paper, table, gold)."""
    found={}
    for item_id,v in json.loads((SHEETS/"key.json").read_text())["items"].items():
        key=(v["paper"],v["table"] or "",v["gold"])
        if key in found:
            continue
        lines=[]
        for raw in (SHEETS/"pages"/f"{item_id}.txt").read_text(encoding="utf-8").split("\n"):
            ident,_,text=raw.partition(" ")
            lines.append({"id":ident,"text":text})
        found[key]={"lines":lines,"answerable":v["gold_in_excerpt"]}
    return found


def row_for(key,page,rec):
    return {"lines":page["lines"],"query":rec["query"],"table":rec["table"],"page":rec["page"]}


def show_question(label,key,row):
    q=row["query"]
    print()
    print(CYAN(f"=== {label}: arXiv:{key[0]}, Table {key[1] or '-'}, PDF page {row['page']} ==="))
    if label in STORY:
        print(DIM(f"    what to watch: {STORY[label]}"))
    print(f"    Task {BOLD(q['Task'])} | eval set {BOLD(q['Test-Dataset'])} | metric {BOLD(q['Metric'])}")
    print(f"    reference answer (hidden from the model): {YELLOW(key[2])}")
    gold=ev.number(key[2])
    holding=[l for l in row["lines"] if gold in ev.numbers_in(l["text"])]
    print(f"    excerpt: {len(row['lines'])} numbered lines; the reference appears on "
          + (", ".join(l["id"] for l in holding) if holding else RED("no line (page selector missed it)")))
    for l in holding[:2]:
        print(DIM(f"      {l['id']} {l['text'][:110]}"))


def verdict(cond,answer,row,key,seconds=None,tokens=None,match=None):
    source={l["id"]:l["text"] for l in row["lines"]}
    valid,value,ids,grounded=ev.decode(answer,source)
    correct=valid and ev.number(value)==ev.number(key[2])
    print()
    print(BOLD(f"  [{NAMES[cond]}]"))
    for line in answer.strip().splitlines()[:6]:
        print(DIM("    | ")+line[:110])
    parts=[GREEN("VALID JSON") if valid else RED("INVALID: a program cannot read this")]
    if valid:
        parts.append(f"value {BOLD(str(value))}")
        parts.append(GREEN("CORRECT") if correct else RED(f"WRONG (reference {key[2]})"))
        if value is not None:
            parts.append(GREEN("cited line holds it") if grounded else RED("cited line does not hold it"))
    else:
        loose=ev.number(str(json_value(answer))) if json_value(answer) is not None else None
        if loose is not None:
            parts.append(("the number inside is " + (GREEN(f"right ({json_value(answer)})") if loose==ev.number(key[2])
                          else RED(f"wrong ({json_value(answer)})"))))
    print("    -> "+" | ".join(parts))
    extra=[]
    if seconds is not None:
        extra.append(f"{seconds:.1f}s")
    if tokens is not None:
        extra.append(f"{tokens} prompt tokens")
    if match is not None:
        extra.append("identical to the recorded study run" if match else "differs from the recorded study run")
    if extra:
        print(DIM("       "+" · ".join(extra)))
    return valid,correct


def json_value(answer):
    """What a human would read as the answer, ignoring format: used only to explain an INVALID verdict."""
    import re
    m=re.search(r'"value"\s*:\s*"?([-+]?[\d.,]+)',answer)
    return m.group(1) if m else None


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--case",default="both",help="success, failure, both, or PAPER:TABLE from --list")
    p.add_argument("--conditions",nargs="+",default=["bare","bare_format","v2"],choices=list(RECORDED))
    p.add_argument("--replay",action="store_true",help="show recorded responses; no model needed")
    p.add_argument("--list",action="store_true")
    args=p.parse_args()

    pages,rec=cases(),recorded()
    if args.list:
        for (paper,table,gold),v in sorted(pages.items()):
            r=rec[("v2",paper,table,gold)]
            tag="" if v["answerable"] else "  (reference not on supplied page)"
            print(f"{paper}:{table or '-'}  gold {gold:>7}  {r['query']['Test-Dataset'][:30]:30} {r['query']['Metric'][:18]}{tag}")
        return
    if args.case=="both":
        chosen=[("success",SHOWCASE["success"]),("failure",SHOWCASE["failure"])]
    elif args.case in SHOWCASE:
        chosen=[(args.case,SHOWCASE[args.case])]
    else:
        paper,_,table=args.case.partition(":")
        table="" if table=="-" else table
        hits=[k for k in pages if k[0]==paper and (not table or k[1]==table)]
        if not hits:
            raise SystemExit(f"{args.case} is not one of the 20 stored probes; see --list")
        chosen=[(f"{k[0]}:{k[1] or '-'}",k) for k in hits]

    model=tokenizer=None
    if not args.replay:
        try:
            from mlx_lm import batch_generate,load
            from mlx_lm.sample_utils import make_sampler
        except ImportError:
            raise SystemExit("mlx-lm is not installed (pip install -r experiment/requirements.txt); "
                             "use --replay to show the recorded study responses instead.")
        print(DIM(f"loading {ev.MODEL} @ {ev.VERSION[:8]} ..."),flush=True)
        model,tokenizer=load(ev.MODEL,revision=ev.VERSION)
        sampler=make_sampler(temp=0)
    print(BOLD("Paper-to-Matrix demo")+DIM(f" · {'recorded study responses' if args.replay else 'live, greedy, one call, 120-token cap'}"))

    for label,key in chosen:
        page=pages[key]
        row=row_for(key,page,rec[("v2",*key)])
        show_question(label,key,row)
        for cond in args.conditions:
            stored=rec[(cond,*key)]
            if args.replay:
                verdict(cond,stored["generated_text"],row,key)
                continue
            system,_=ev.condition_text(cond)
            messages=[{"role":"system","content":system},{"role":"user","content":ev.question(row)}]
            prompt=tokenizer.encode(tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True),
                                    add_special_tokens=False)
            start=time.perf_counter()
            out=batch_generate(model,tokenizer,[prompt],max_tokens=ev.CAP,sampler=sampler,verbose=False).texts[0]
            seconds=time.perf_counter()-start
            verdict(cond,out,row,key,seconds,len(prompt),out.strip()==stored["generated_text"].strip())
            if len(prompt)!=stored["prompt_tokens"]:
                print(RED(f"       note: prompt is {len(prompt)} tokens, the study's was {stored['prompt_tokens']}"))
    print()
    print(DIM("Takeaway: the skill changes whether the answer is machine-readable, not which number the model reads."))


if __name__=="__main__":
    main()
