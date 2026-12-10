"""Freeze 30 extraction probes with document-level separation over MetaLead."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import re
import time
from urllib.parse import urlparse
from urllib.error import HTTPError, URLError

import corpus_utils as base
from corpus_utils import candidate_groups, locate_page

DEV_PAPERS=4
MAX_TEST_PAPERS=30
MAX_TEST_PROBES=30


def stable_key(*fields):
    return hashlib.sha256(repr((base.SEED,*fields)).encode()).hexdigest()


def open_pdf(url):
    attempts=[url]
    if urlparse(url).hostname=="arxiv.org":
        alternate=url.removesuffix(".pdf") if url.endswith(".pdf") else url+".pdf"
        attempts.append(alternate)
    failures=[]
    for attempt in attempts:
        try:
            data=base.read_url(attempt)
        except HTTPError as exc:
            failures.append(f"HTTP {exc.code}")
            if exc.code in (403,429):
                break
            continue
        except (URLError,TimeoutError) as exc:
            failures.append(type(exc).__name__)
            continue
        if data.startswith(b"%PDF") and len(data)<=28_000_000:
            return data
        failures.append("response was not a PDF or exceeded 28 MB")
    raise ValueError(", ".join(failures))


def record_rows(item):
    filename,doc=item
    paper_id=filename.removesuffix(".pdf")
    url=doc["PaperURL"].strip()
    explicit,inferred=candidate_groups(doc)
    if not (explicit or inferred):
        return paper_id,[],"no unique annotated proposed result"
    if urlparse(url).hostname not in {"arxiv.org","aclanthology.org","journals.flvc.org","proceedings.mlr.press"}:
        return paper_id,[],"unsupported source host"
    try:
        raw=open_pdf(url)
        pages,locators=base.pdf_context(raw)
    except Exception as exc:
        return paper_id,[],str(exc)
    digest=hashlib.sha256(raw).hexdigest()
    choices=sorted(explicit,key=lambda row: stable_key(paper_id,row[0],row[1]))
    choices=[x for x in choices if x[0] in locators]+sorted(inferred,key=lambda row: stable_key(paper_id,row[1]))
    rows=[]
    used=set()
    for table,key,gold in choices:
        if key in used:
            continue
        if table:
            page,offset=locators[table][0]
            locator="caption"
        else:
            page=locate_page(pages,key)
            if page is None:
                continue
            offset=len(pages[page])//2
            locator="retrieval"
        text=pages[page]
        if len(text)>7500:
            start=max(0,min(offset-3700,len(text)-7500))
            text=text[start:start+7500]
        lines=[{"id":f"L{i+1:03}","text":line.strip()} for i,line in enumerate(text.splitlines())]
        rows.append({"id":paper_id,"probe_id":f"{paper_id}:{len(rows)+1}",
                     "pdf_url":url,"pdf_sha256":digest,"page":page+1,"table":table,
                     "locator":locator,"query":dict(zip(base.FIELDS,key,strict=True)),
                     "lines":lines,"gold":str(gold)})
        used.add(key)
        if len(rows)==5:
            break
    return paper_id,rows,None if rows else "no matching caption or lexical page"


def interleave(groups,n):
    return [row for rank in range(5) for group in groups for row in group[rank:rank+1]][:n]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--annotations",type=Path)
    args=cli.parse_args()
    args.out.mkdir()
    raw=args.annotations.read_bytes() if args.annotations else base.read_url(base.URL)
    documents=json.loads(raw)
    with ThreadPoolExecutor(max_workers=3) as pool:
        entries=list(pool.map(record_rows,documents.items()))
    included=sorted(((paper,rows) for paper,rows,_ in entries if rows),key=lambda x:stable_key(x[0]))
    dev=interleave([rows for _,rows in included[:DEV_PAPERS]],8)
    test=interleave([rows for _,rows in included[DEV_PAPERS:DEV_PAPERS+MAX_TEST_PAPERS]],MAX_TEST_PROBES)
    if len(test)<20:
        raise SystemExit(f"Need 20 held-out probes; found {len(test)}. {[(p,e) for p,r,e in entries if e]}")
    assert not ({r["id"] for r in dev}&{r["id"] for r in test})
    for name,rows in (("dev",dev),("test",test)):
        base.write(args.out/f"{name}.json",rows)
    manifest={"revision":base.REV,"annotations_sha256":hashlib.sha256(raw).hexdigest(),
        "seed":base.SEED,"unit":"benchmark-result query","split_unit":"paper",
        "eligible_papers":len(included),"omitted":[{"id":p,"reason":e} for p,r,e in entries if e],
        "dev":[{"paper":r["id"],"probe_id":r["probe_id"],"pdf_sha256":r["pdf_sha256"],"locator":r["locator"]} for r in dev],
        "test":[{"paper":r["id"],"probe_id":r["probe_id"],"pdf_sha256":r["pdf_sha256"],"locator":r["locator"]} for r in test]}
    base.write(args.out/"manifest.json",manifest)
    print("Development",len(dev),"probes across",len({r["id"] for r in dev}),"papers")
    print("Held-out",len(test),"probes across",len({r["id"] for r in test}),"papers",flush=True)


if __name__=="__main__":
    main()
