"""Shared functions for the pinned MetaLead corpus and PDF extraction."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.request import Request, urlopen

REV = "bfe4720e8e235238a81d3cc1305eeb7ecc0969aa"


URL = f"https://raw.githubusercontent.com/RoelTim/metalead/{REV}/annotations/metalead_annotations.json"


SEED = "csc5051-paper-to-matrix-20261129"


FIELDS = ("Task", "Train-Dataset", "Test-Dataset", "Metric")


TABLE = re.compile(r"\btable\s+([A-Z]?\d+)\b", re.I)


CAPTION = re.compile(r"(?im)^\s*table\s+([A-Z]?\d+)\s*[:.\-]")


ANCHOR = re.compile(r"(?im)^\s*table\s+([A-Z]?\d+)\s*$")


def write(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def read_url(url):
    req = Request(url, headers={"User-Agent": "CSC5051 reproducibility exercise; public research PDF"})
    with urlopen(req, timeout=26) as response:
        return response.read(28_000_001)


def candidates(document):
    groups = {}
    for row in document["TDMs"]:
        if str(row.get("Experiment-Type", "")).casefold().strip() != "proposed method":
            continue
        match = TABLE.search(str(row.get("Notes", "")))
        if not match:
            continue
        key = tuple(str(row.get(field, "")).strip() for field in FIELDS)
        if any(t.casefold() in ("", "none", "n/a", "unknown", "unspecified") for t in (key[2],key[3])):
            continue
        try:
            score = Decimal(str(row.get("Result"))).normalize()
        except InvalidOperation:
            continue
        if score.is_finite():
            groups.setdefault((match[1].upper(), key), set()).add(score)
    return [(table,key,next(iter(scores))) for (table,key),scores in groups.items() if len(scores)==1]


def pdf_context(content):
    import fitz
    with fitz.open(stream=content, filetype="pdf") as doc:
        pages = []
        for page in doc:
            text = page.get_text(sort=True)
            # Remove blank rows without changing the within-line table alignment.
            pages.append("\n".join(x.rstrip() for x in text.splitlines() if x.strip()))
    located = {}
    for index,page in enumerate(pages):
        for regex in (CAPTION,ANCHOR):
            for match in regex.finditer(page):
                located.setdefault(match[1].upper(),[]).append((index,match.start()))
    return pages, located

WORD = re.compile(r"[a-z0-9]+", re.I)


NUMBER = re.compile(r"\d+[.]\d+")


STOP = {"test","train","dev","data","score","results","set","task","dataset"}


def candidate_groups(document):
    with_table = candidates(document)
    global_values = defaultdict(set)
    for row in document["TDMs"]:
        if str(row.get("Experiment-Type","")).strip().casefold() != "proposed method":
            continue
        target = tuple(str(row.get(k,"")).strip() for k in FIELDS)
        if any(s.casefold() in ("","none","unknown","unspecified","n/a") for s in (target[2],target[3])):
            continue
        try:
            value=Decimal(str(row.get("Result"))).normalize()
        except InvalidOperation:
            continue
        if value.is_finite():
            global_values[target].add(value)
    return with_table, [(None,key,next(iter(values))) for key,values in global_values.items() if len(values)==1]


def terms(name):
    return set(WORD.findall(name.lower().replace("rogue","rouge"))) - STOP


def locate_page(pages,key):
    _,_,dataset,metric = key
    data, measure = terms(dataset), terms(metric)
    scored=[]
    for i,text in enumerate(pages):
        tokens = terms(text)
        a = len(data & tokens) / max(1,len(data))
        b = len(measure & tokens) / max(1,len(measure))
        density=min(50,len(NUMBER.findall(text)))
        score=2*a + b + density/45
        scored.append((score,a,b,density,-i))
    score,a,b,density,negative_index=max(scored,default=(0,0,0,0,0))
    return -negative_index if a>0 and b>0 and density>=3 else None
