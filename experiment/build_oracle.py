"""Rebuild the frozen held-out probes with oracle retrieval: every excerpt is
guaranteed to contain the reference value where the PDF text contains it at all.

Why this exists. Each held-out probe shows the model ONE page excerpt, capped at
7,500 characters, chosen by `build_corpus.py` from the table caption or, failing
that, from lexical overlap. On 8 of the 30 held-out probes the reference value is
not inside that excerpt, so a wrong answer there is a retrieval failure, not an
extraction failure, and the two are not separable in the main table. This script
replaces the page/window selection with an oracle that is allowed to see the
reference value, and changes nothing else: same model, same budget, same
instruction texts, same scorer. The difference between a condition's score here
and in `results/heldout` is that condition's retrieval loss.

The oracle is applied only where it is needed. A probe whose frozen excerpt
already contains the reference value is copied verbatim, so any change in the
scores comes from the repaired probes alone.

This is a post-hoc diagnostic split, like `build_extension.py`. It is NOT merged
into dev or test, and it does not touch `locked_conditions.json`: the
pre-registered three-condition result stands on the frozen input.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import corpus_utils as source
from corpus_utils import pdf_context
from build_corpus import open_pdf
from evaluate import FIND, number, numbers_in

WINDOW=7500
LEAD=3700


def excerpt(text,offset):
    """The same fixed window build_corpus.py cuts, centred on `offset`."""
    if len(text)>WINDOW:
        start=max(0,min(offset-LEAD,len(text)-WINDOW))
        text=text[start:start+WINDOW]
    return [{"id":f"L{i+1:03}","text":line.strip()} for i,line in enumerate(text.splitlines())]


def occurrences(pages,gold):
    """(page_index, character offset) of every literal printing of the reference value."""
    found=[]
    for index,text in enumerate(pages):
        for match in FIND.finditer(text):
            if number(match[0])==gold:
                found.append((index,match.start()))
    return found


def rebuild(row,pages,locators):
    gold=Decimal(row["gold"])
    if any(gold in numbers_in(line["text"]) for line in row["lines"]):
        return {**row,"oracle_status":"unchanged"}
    hits=occurrences(pages,gold)
    if not hits:
        # The value is not in the extractable text of any page: not a retrieval
        # failure at all. Left exactly as frozen and reported as unrecoverable.
        return {**row,"oracle_status":"unrecoverable"}
    caption_pages=[p for p,_ in locators.get((row["table"] or "").upper(),[])]
    preferred=[h for h in hits if h[0] in caption_pages] or hits
    page,offset=min(preferred)
    status="rewindowed" if page+1==row["page"] else "page_changed"
    return {**row,"page":page+1,"locator":"oracle","lines":excerpt(pages[page],offset),
            "oracle_status":status}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--corpus",type=Path,required=True,help="directory holding the frozen test.json")
    cli.add_argument("--lock",type=Path,required=True,help="locked_conditions.json")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()

    lock=json.loads(args.lock.read_text())
    frozen_bytes=(args.corpus/"test.json").read_bytes()
    if sha256(frozen_bytes).hexdigest()!=lock["test_input_sha256"]:
        raise SystemExit("Input is not the frozen held-out corpus.")
    rows=json.loads(frozen_bytes)

    papers=sorted({(r["id"],r["pdf_url"],r["pdf_sha256"]) for r in rows})
    def fetch(entry):
        paper,url,digest=entry
        raw=open_pdf(url)
        if sha256(raw).hexdigest()!=digest:
            raise SystemExit(f"PDF version changed for {paper}.")
        return paper,pdf_context(raw)
    with ThreadPoolExecutor(max_workers=3) as pool:
        documents=dict(pool.map(fetch,papers))

    rebuilt=[rebuild(r,*documents[r["id"]]) for r in rows]
    args.out.mkdir()
    source.write(args.out/"test.json",rebuilt)
    text=json.dumps(rebuilt,ensure_ascii=False,indent=2)+"\n"
    counts={}
    for r in rebuilt:
        counts[r["oracle_status"]]=counts.get(r["oracle_status"],0)+1
    source.write(args.out/"oracle_lock.json",{
        "derived_from":"locked_conditions.json held-out input (post-hoc oracle-retrieval variant)",
        "conditions":lock["conditions"],"manifest_sha256":lock["manifest_sha256"],
        "test_input_sha256":sha256(text.encode()).hexdigest(),
        "model_revision":lock["model_revision"],"run_after_development":True,
        "pre_registered_conditions_unchanged":True})
    source.write(args.out/"oracle_manifest.json",{
        "purpose":"separate retrieval error from extraction error",
        "source_input_sha256":lock["test_input_sha256"],"n":len(rebuilt),"status_counts":counts,
        "probes":[{"probe_id":r["probe_id"],"paper":r["id"],"table":r["table"],
                   "frozen_page":next(o["page"] for o in rows if o["probe_id"]==r["probe_id"]),
                   "oracle_page":r["page"],"status":r["oracle_status"]} for r in rebuilt]})
    print(counts,flush=True)


if __name__=="__main__":
    main()
