"""Build blinded, independently shuffled rating sheets for three human raters.

Why this exists. Brief A9 asks for "task success on a blinded rubric". Every number in the main
table comes from a deterministic scorer, which can only ask whether a response matches the
reference *in the required format*. The project's claim is that the skill buys format compliance
and not accuracy, so a rubric that also scored format would only restate the scorer. The rubric
here therefore judges content and **ignores format entirely**: it is the one measurement that can
confirm or contradict the main finding from outside the scorer.

What this script guarantees:
  * condition labels never appear in a rater's files; each response gets an opaque item id
  * every rater sees every item, so Krippendorff's alpha is defined on full overlap
  * each rater gets an independent shuffle, seeded and therefore reproducible
  * the three responses to one probe are never adjacent in any rater's order, and each item gets
    its own copy of the page excerpt, so nothing tells a rater which items belong together; items
    are judged on their own rather than silently compared
  * calibration items come from the development split, so discussing them cannot contaminate
    the held-out items being rated

`key.json` maps item ids back to conditions. Raters must not open it.
"""
import argparse
import csv
import json
from pathlib import Path
import random

HERE=Path(__file__).resolve().parent
CONDITIONS=("bare","v1","v2")
RATERS=("A","B","C")


def load(run,condition):
    return json.loads((run/f"{condition}.json").read_text())["records"]


def spread(items,key,rng,tries=400):
    """A shuffle in which no two items from the same probe are adjacent."""
    for _ in range(tries):
        rng.shuffle(items)
        if all(key(a)!=key(b) for a,b in zip(items,items[1:])):
            return items
    raise SystemExit("Could not separate same-probe items; reduce the number of conditions.")


def render(item,n,total):
    r=item["record"]
    q=r["query"]
    cited="\n".join(f"  {i}: {r['_source'].get(i,'(line id not in the excerpt)')}"
                    for i in r["line_ids"]) or "  (none cited)"
    return f"""
### {n}/{total} — `{item['item_id']}`

**Question.** What value does the authors' proposed method report in {('Table '+str(r['table'])) if r['table'] else 'the excerpt'}?
Task: {q['Task']} · Train: {q['Train-Dataset']} · Eval: {q['Test-Dataset']} · Metric: {q['Metric']}

**Reference value:** `{r['gold']}`   ·   full page excerpt: `pages/{item['page_file']}`

**The response, verbatim:**
```
{r['generated_text'].strip() or '(empty response)'}
```

**Lines it cited:**
```
{cited}
```

---
"""


def build(records,split,rng):
    items=[]
    for condition,rows in records.items():
        for r in rows:
            r["_source"]={l["id"]:l["text"] for l in r.get("_lines",[])}
            items.append({"probe":f"{r['paper_id']}|{r['table']}|{tuple(r['query'].values())}",
                          "condition":condition,"record":r,"split":split})
    rng.shuffle(items)
    for n,item in enumerate(items,1):
        item["item_id"]=f"{'C' if split=='calibration' else 'X'}{n:03d}"
    return items


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--heldout",type=Path,required=True,help="results/heldout")
    cli.add_argument("--dev",type=Path,nargs="+",required=True,
                     help="results/dev_initial results/dev_revision")
    cli.add_argument("--corpus",type=Path,required=True,help="directory with test.json and dev.json")
    cli.add_argument("--probes",type=int,default=20,help="how many held-out probes to rate")
    cli.add_argument("--calibration",type=int,default=10,help="how many development items to practise on")
    cli.add_argument("--seed",type=int,default=5051)
    cli.add_argument("--out",type=Path,default=HERE/"sheets")
    args=cli.parse_args()

    rng=random.Random(args.seed)
    pages={}
    for name,split in (("test","heldout"),("dev","dev")):
        for row in json.loads((args.corpus/f"{name}.json").read_text()):
            pages[(split,row["paper_id"] if "paper_id" in row else row["id"],row["page"],
                   tuple(row["query"].values()))]=row["lines"]

    def attach(rows,split):
        for r in rows:
            r["_lines"]=pages[(split,r["paper_id"],r["page"],tuple(r["query"].values()))]
        return rows

    heldout={c:attach(load(args.heldout,c),"heldout") for c in CONDITIONS}
    chosen=rng.sample(sorted({r["paper_id"]+"|"+str(r["page"])+"|"+str(r["query"])
                              for r in heldout["bare"]}),args.probes)
    heldout={c:[r for r in rows if r["paper_id"]+"|"+str(r["page"])+"|"+str(r["query"]) in chosen]
             for c,rows in heldout.items()}

    dev={}
    for c in CONDITIONS:
        for d in args.dev:
            if (d/f"{c}.json").exists():
                dev[c]=attach(load(d,c),"dev")
                break

    rated=build(heldout,"heldout",rng)
    practice=build(dev,"calibration",rng)[:args.calibration]

    args.out.mkdir(parents=True)
    (args.out/"pages").mkdir()
    for item in rated+practice:
        r=item["record"]
        item["page_file"]=f"{item['item_id']}.txt"
        (args.out/"pages"/item["page_file"]).write_text(
            "\n".join(f"{l['id']} {l['text']}" for l in r["_lines"]),encoding="utf-8")

    for rater in RATERS:
        order=spread(list(rated),lambda i:i["probe"],random.Random(args.seed+ord(rater)))
        body="".join(render(it,n,len(order)) for n,it in enumerate(order,1))
        (args.out/f"rater_{rater}_items.md").write_text(
            f"# Rating sheet — rater {rater}\n\nRead `RATING_GUIDE.md` first, do the calibration "
            f"round in `calibration_items.md`, then score every item below in "
            f"`rater_{rater}.csv`.\n\nYour order is yours alone. Do not compare sheets, and do not "
            f"open `key.json`.\n{body}",encoding="utf-8")
        with (args.out/f"rater_{rater}.csv").open("w",newline="",encoding="utf-8") as f:
            w=csv.writer(f)
            w.writerow(["item_id","success_0_1_2","machine_readable_0_1","unsupported_0_1","note"])
            for it in order:
                w.writerow([it["item_id"],"","","",""])

    body="".join(render(it,n,len(practice)) for n,it in enumerate(practice,1))
    (args.out/"calibration_items.md").write_text(
        "# Calibration round (development split — not scored)\n\nScore these together, compare, "
        "and settle every disagreement before starting the real sheets.\n"+body,encoding="utf-8")

    (args.out/"key.json").write_text(json.dumps(
        {"seed":args.seed,"probes":args.probes,"raters":list(RATERS),
         "note":"Raters must not open this file.",
         "items":{it["item_id"]:{"condition":it["condition"],"paper":it["record"]["paper_id"],
                   "table":it["record"]["table"],"gold":it["record"]["gold"],
                   "scorer_valid":it["record"]["valid"],"scorer_exact":it["record"]["correct"],
                   "gold_in_excerpt":it["record"]["gold_present_in_excerpt"]}
                  for it in rated}},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"{len(rated)} items to rate ({args.probes} probes x {len(CONDITIONS)} conditions), "
          f"{len(practice)} calibration items, {len(RATERS)} sheets in {args.out}")


if __name__=="__main__":
    main()
