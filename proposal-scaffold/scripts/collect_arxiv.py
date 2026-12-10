"""Select the study's arXiv papers following data/README.md.

Three stages, each a subcommand:
  pool    enumerate eligible metadata from the arXiv API      -> <out>/pool.jsonl
  screen  shuffle the pool, download PDFs in that order,
          check page count and the results-table heuristic     -> <out>/candidates.csv
  freeze  after people fill the `human_confirmed` column,
          take the first n_dev + n_heldout confirmed papers    -> data/splits/*.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import arxiv
import requests
import yaml
from pypdf import PdfReader

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / "config.yaml"
DEFAULT_OUT = REPO / "data" / "raw"
SPLITS_DIR = REPO / "data" / "splits"

DATE_FROM = "2026-01-01"
DATE_TO = "2026-11-15"
REQUEST_DELAY_S = 3.0
USER_AGENT = "paper2matrix-skill/0.1 (course research script; arXiv API terms respected)"

EXCLUDE_TITLE = re.compile(
    r"\b(survey|systematic review|literature review|a review of|scoping review|"
    r"position paper|tutorial|overview of|primer)\b|^position\s*:",
    re.IGNORECASE,
)
FLAG_TITLE = re.compile(r"\b(dataset|benchmark|corpus|theor(y|em|etical)|we argue)\b", re.IGNORECASE)
FLAG_ABSTRACT = re.compile(r"\b(we argue|this position|this survey|we review|theoretical analysis|we prove)\b", re.IGNORECASE)
WITHDRAWN = re.compile(r"\bwithdrawn\b", re.IGNORECASE)
COMMENT_PAGES = re.compile(r"(\d+)\s*(?:pages|pp\.?)\b", re.IGNORECASE)
# A line that is only the references heading, optionally numbered ("7 References", "VII. REFERENCES").
REFERENCES_HEADING = re.compile(r"^\s*(?:(?:\d+|[IVX]+)\.?\s+)?(?:references|bibliography)\s*$", re.IGNORECASE)
REFERENCES_FIRST_PAGE = 3  # a heading on pages 1-2 is a table of contents or a running header, not the section

TABLE_CAPTION = re.compile(r"^\s*Table\s+(\d+|[IVX]+)\s*[:.|]", re.IGNORECASE | re.MULTILINE)
NUMBER = re.compile(r"(?<![\w.])[-+±]?\d+(?:\.\d+)?%?(?![\w])")
DECIMAL = re.compile(r"\d+\.\d+")
TABLE_WINDOW_LINES = 40
MIN_NUMBERS_PER_LINE = 3
MIN_DENSE_LINES = 3

CSV_FIELDS = [
    "order", "arxiv_id", "version", "title", "primary_category", "published",
    "main_pages", "pdf_pages", "references_page", "table_captions", "dense_lines_near_tables", "auto_table_pass",
    "auto_status", "auto_flags", "sha256", "human_confirmed", "human_note",
]

_last_request = 0.0


def load_config() -> dict:
    return yaml.safe_load(CONFIG.read_text())["data"]


def polite_wait() -> None:
    global _last_request
    wait = REQUEST_DELAY_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.monotonic()


def base_id(short_id: str) -> str:
    return re.sub(r"v\d+$", "", short_id)


def date_chunks(start: date, end: date, days: int):
    cur = start
    while cur <= end:
        stop = min(cur + timedelta(days=days - 1), end)
        yield cur, stop
        cur = stop + timedelta(days=1)


# ---------------------------------------------------------------- pool

def cmd_pool(args: argparse.Namespace) -> None:
    cfg = load_config()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    start, end = date.fromisoformat(args.date_from), date.fromisoformat(args.date_to)
    cats = set(cfg["categories"])
    client = arxiv.Client(page_size=args.page_size, delay_seconds=REQUEST_DELAY_S, num_retries=5)

    seen: dict[str, dict] = {}
    for cat in cfg["categories"]:
        for lo, hi in date_chunks(start, end, args.chunk_days):
            query = f"cat:{cat} AND submittedDate:[{lo:%Y%m%d}0000 TO {hi:%Y%m%d}2359]"
            search = arxiv.Search(query=query, max_results=args.limit_per_query,
                                  sort_by=arxiv.SortCriterion.SubmittedDate,
                                  sort_order=arxiv.SortOrder.Ascending)
            n = 0
            for r in client.results(search):
                n += 1
                pub = r.published.astimezone(timezone.utc).date()
                if r.primary_category not in cats or not (start <= pub <= end):
                    continue
                sid = r.get_short_id()
                seen[base_id(sid)] = {
                    "arxiv_id": base_id(sid),
                    "version": sid[len(base_id(sid)):],
                    "title": " ".join(r.title.split()),
                    "abstract": " ".join(r.summary.split()),
                    "comment": r.comment or "",
                    "primary_category": r.primary_category,
                    "published": pub.isoformat(),
                    "pdf_url": r.pdf_url,
                }
            print(f"{cat} {lo}..{hi}: {n} fetched, pool now {len(seen)}", file=sys.stderr)

    path = out / "pool.jsonl"
    with path.open("w") as f:
        for key in sorted(seen):
            f.write(json.dumps(seen[key], ensure_ascii=False) + "\n")
    print(f"wrote {len(seen)} records to {path}")


# ---------------------------------------------------------------- screen

def metadata_status(rec: dict) -> tuple[str, list[str]]:
    flags = []
    if WITHDRAWN.search(rec["comment"]) or WITHDRAWN.search(rec["abstract"][:300]):
        return "excluded:withdrawn", flags
    if EXCLUDE_TITLE.search(rec["title"]):
        return "excluded:title_keyword", flags
    m = COMMENT_PAGES.search(rec["comment"])
    if m and int(m.group(1)) > load_config()["max_total_pages"]:
        # A stated count covers some of the PDF's pages, so the whole PDF is at least that long and
        # must fail the total cap. Stated counts say nothing reliable about main-text length.
        return "excluded:comment_pages", flags
    if FLAG_TITLE.search(rec["title"]):
        flags.append("title_mentions_dataset_or_theory")
    if FLAG_ABSTRACT.search(rec["abstract"]):
        flags.append("abstract_suggests_survey_position_or_theory")
    return "ok", flags


def download_pdf(url: str, dest: Path) -> None:
    polite_wait()
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=120)
    resp.raise_for_status()
    if not resp.content.startswith(b"%PDF"):
        raise ValueError("response is not a PDF")
    dest.write_bytes(resp.content)


def table_features(reader: PdfReader) -> tuple[int, int]:
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    lines = text.splitlines()
    caption_lines = [i for i, line in enumerate(lines) if TABLE_CAPTION.match(line)]
    dense = set()
    for i in caption_lines:
        for j in range(max(0, i - TABLE_WINDOW_LINES), min(len(lines), i + TABLE_WINDOW_LINES + 1)):
            if len(NUMBER.findall(lines[j])) >= MIN_NUMBERS_PER_LINE and DECIMAL.search(lines[j]):
                dense.add(j)
    return len({TABLE_CAPTION.match(lines[i]).group(1).upper() for i in caption_lines}), len(dense)


def references_page(reader: PdfReader) -> int | None:
    """1-based page on which the references section starts, or None if no heading is found."""
    for i, page in enumerate(reader.pages, start=1):
        if i < REFERENCES_FIRST_PAGE:
            continue
        if any(REFERENCES_HEADING.match(line) for line in (page.extract_text() or "").splitlines()):
            return i
    return None


def english_ratio(reader: PdfReader) -> float:
    text = "".join((p.extract_text() or "") for p in reader.pages[:2])
    letters = [c for c in text if c.isalpha()]
    return sum(c.isascii() for c in letters) / len(letters) if letters else 0.0


def shuffled_pool(pool_path: Path, seed: int) -> list[dict]:
    records = [json.loads(line) for line in pool_path.read_text().splitlines() if line.strip()]
    records.sort(key=lambda r: r["arxiv_id"])
    random.Random(seed).shuffle(records)
    return records


def cmd_screen(args: argparse.Namespace) -> None:
    cfg = load_config()
    out = Path(args.out_dir)
    pdf_dir = out / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pool = shuffled_pool(out / "pool.jsonl", cfg["split_seed"])
    target = args.target or cfg["n_papers"] + args.buffer
    csv_path = out / "candidates.csv"

    previous = {}
    if csv_path.exists():
        with csv_path.open() as f:
            previous = {row["arxiv_id"]: row for row in csv.DictReader(f)}

    rows, passed, downloads = [], 0, 0
    for order, rec in enumerate(pool):
        if passed >= target:
            break
        if rec["arxiv_id"] in previous:
            row = previous[rec["arxiv_id"]]
            rows.append(row)
            passed += row["auto_status"] == "candidate"
            continue

        status, flags = metadata_status(rec)
        row = {k: "" for k in CSV_FIELDS}
        row.update(order=order, arxiv_id=rec["arxiv_id"], version=rec["version"], title=rec["title"],
                   primary_category=rec["primary_category"], published=rec["published"])
        if status == "ok":
            pdf = pdf_dir / f"{rec['arxiv_id']}{rec['version']}.pdf"
            if not pdf.exists() and args.max_downloads is not None and downloads >= args.max_downloads:
                print(f"stopped: reached --max-downloads {args.max_downloads}", file=sys.stderr)
                break
            try:
                if not pdf.exists():
                    download_pdf(rec["pdf_url"], pdf)
                    downloads += 1
                reader = PdfReader(pdf)
                pages = len(reader.pages)
                row["pdf_pages"] = pages
                row["sha256"] = hashlib.sha256(pdf.read_bytes()).hexdigest()
                ref_page = references_page(reader) if pages <= cfg["max_total_pages"] else None
                if ref_page is not None:
                    row["references_page"] = row["main_pages"] = ref_page
                if pages > cfg["max_total_pages"]:
                    status = "excluded:total_pages"
                elif ref_page is None and pages < cfg["min_pages"]:
                    status = "excluded:main_pages"  # main text cannot be longer than the whole PDF
                elif ref_page is not None and not (cfg["min_pages"] <= ref_page <= cfg["max_pages"]):
                    status = "excluded:main_pages"
                else:
                    if ref_page is None:
                        # Main-text length unknown: a person counts it during confirmation.
                        flags.append("references_heading_not_found")
                    n_tables, n_dense = table_features(reader)
                    row["table_captions"], row["dense_lines_near_tables"] = n_tables, n_dense
                    table_ok = n_tables >= 1 and n_dense >= MIN_DENSE_LINES
                    row["auto_table_pass"] = "yes" if table_ok else "no"
                    if english_ratio(reader) < 0.9:
                        flags.append("possibly_not_english")
                    status = "candidate" if table_ok else "excluded:no_results_table"
            except Exception as e:  # network or unreadable PDF: record it, keep walking
                status = f"error:{type(e).__name__}"
        row["auto_status"], row["auto_flags"] = status, ";".join(flags)
        rows.append(row)
        passed += status == "candidate"
        print(f"[{order}] {rec['arxiv_id']} {status} main={row['main_pages']} pdf={row['pdf_pages']}", file=sys.stderr)

    with csv_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"walked {len(rows)} of {len(pool)} pool records, {passed} automatic candidates, "
          f"{downloads} new downloads -> {csv_path}")


# ---------------------------------------------------------------- freeze

def cmd_freeze(args: argparse.Namespace) -> None:
    cfg = load_config()
    out = Path(args.out_dir)
    n_dev, n_held = cfg["n_dev"], cfg["n_heldout"]
    dev_path, held_path = SPLITS_DIR / "dev.json", SPLITS_DIR / "heldout.json"
    if args.freeze and (dev_path.exists() or held_path.exists()):
        sys.exit("split files already exist; refusing to overwrite a frozen split")

    with (out / "candidates.csv").open() as f:
        rows = sorted(csv.DictReader(f), key=lambda r: int(r["order"]))

    kept = []
    for row in rows:
        if len(kept) == n_dev + n_held:
            break
        if row["auto_status"] != "candidate":
            continue
        decision = row["human_confirmed"].strip().lower()
        if decision in ("", "?"):
            sys.exit(f"order {row['order']} ({row['arxiv_id']}) is not confirmed yet; "
                     "confirm candidates in order before freezing")
        if decision in ("yes", "y", "1", "true"):
            pdf = out / "pdfs" / f"{row['arxiv_id']}{row['version']}.pdf"
            if hashlib.sha256(pdf.read_bytes()).hexdigest() != row["sha256"]:
                sys.exit(f"{pdf} no longer matches its recorded SHA-256")
            main = row["main_pages"].strip()
            if not main.isdigit() or not (cfg["min_pages"] <= int(main) <= cfg["max_pages"]):
                sys.exit(f"order {row['order']} ({row['arxiv_id']}) is confirmed 'yes' but main_pages is "
                         f"{main or 'empty'}; fill in the counted main-text pages or confirm 'no'")
            kept.append(row)
    if len(kept) < n_dev + n_held:
        sys.exit(f"only {len(kept)} confirmed papers; run `screen` with a larger --target first")

    def entry(row: dict) -> dict:
        pdf = (out / "pdfs" / f"{row['arxiv_id']}{row['version']}.pdf").resolve()
        pdf_path = str(pdf.relative_to(REPO)) if pdf.is_relative_to(REPO) else str(pdf)
        return {"arxiv_id": row["arxiv_id"], "version": row["version"], "title": row["title"],
                "primary_category": row["primary_category"], "published": row["published"],
                "main_pages": int(row["main_pages"]), "pdf_pages": int(row["pdf_pages"]),
                "references_heading_found": bool(row["references_page"].strip()), "sha256": row["sha256"],
                "pdf_path": pdf_path, "human_note": row["human_note"]}

    pool_ids = sorted(json.loads(l)["arxiv_id"] for l in (out / "pool.jsonl").read_text().splitlines() if l.strip())
    meta = {"frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "split_seed": cfg["split_seed"], "pool_size": len(pool_ids),
            "pool_ids_sha256": hashlib.sha256("\n".join(pool_ids).encode()).hexdigest(),
            "screened": len(rows)}
    dev = {"meta": meta, "papers": [entry(r) for r in kept[:n_dev]]}
    held = {"meta": meta, "papers": [entry(r) for r in kept[n_dev:]]}

    if not args.freeze:
        print("dry run (pass --freeze to write the split):")
        for name, part in (("dev", dev), ("heldout", held)):
            print(f"  {name}: " + ", ".join(p["arxiv_id"] + p["version"] for p in part["papers"]))
        return

    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    dev_path.write_text(json.dumps(dev, indent=2, ensure_ascii=False) + "\n")
    held_path.write_text(json.dumps(held, indent=2, ensure_ascii=False) + "\n")
    (SPLITS_DIR / "pool_ids.txt").write_text("\n".join(pool_ids) + "\n")
    with (out / "candidates.csv").open() as src:
        (SPLITS_DIR / "screening_log.csv").write_text(src.read())
    print(f"froze {n_dev} dev + {n_held} held-out papers in {SPLITS_DIR}")


# ---------------------------------------------------------------- cli

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("pool", help="enumerate eligible arXiv metadata")
    sp.add_argument("--out-dir", default=str(DEFAULT_OUT))
    sp.add_argument("--date-from", default=DATE_FROM)
    sp.add_argument("--date-to", default=DATE_TO)
    sp.add_argument("--chunk-days", type=int, default=7, help="days per API query (keeps result offsets small)")
    sp.add_argument("--page-size", type=int, default=200)
    sp.add_argument("--limit-per-query", type=int, default=None, help="test runs only: cap results per query")
    sp.set_defaults(func=cmd_pool)

    ss = sub.add_parser("screen", help="download in shuffled order and apply page/table checks")
    ss.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ss.add_argument("--target", type=int, default=None, help="stop after this many automatic candidates")
    ss.add_argument("--buffer", type=int, default=15, help="extra candidates beyond n_papers to cover human rejections")
    ss.add_argument("--max-downloads", type=int, default=None, help="test runs only: cap new PDF downloads")
    ss.set_defaults(func=cmd_screen)

    sf = sub.add_parser("freeze", help="write data/splits from human-confirmed candidates")
    sf.add_argument("--out-dir", default=str(DEFAULT_OUT))
    sf.add_argument("--freeze", action="store_true", help="actually write the split (default is a dry run)")
    sf.set_defaults(func=cmd_freeze)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
