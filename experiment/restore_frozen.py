"""Reconstruct the declared experiment inputs from the pinned MetaLead annotation and original PDFs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

import corpus_utils as source
from build_corpus import record_rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--lock",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--annotations",type=Path)
    args=p.parse_args()
    lock=json.loads(args.lock.read_text())
    manifest_bytes=args.manifest.read_bytes()
    if sha256(manifest_bytes).hexdigest()!=lock["manifest_sha256"]:
        raise SystemExit("Manifest hash mismatch.")
    manifest=json.loads(manifest_bytes)
    raw=args.annotations.read_bytes() if args.annotations else source.read_url(source.URL)
    if sha256(raw).hexdigest()!=manifest["annotations_sha256"]:
        raise SystemExit("Annotation hash mismatch.")
    docs=json.loads(raw)
    requested={m["paper"]+".pdf" for split in ("dev","test") for m in manifest[split]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        restored=list(pool.map(record_rows,((f,docs[f]) for f in sorted(requested))))
    if failures:=[(paper,error) for paper,rows,error in restored if error]:
        raise SystemExit(f"Could not restore source PDFs: {failures}")
    by_probe={row["probe_id"]:row for _,rows,_ in restored for row in rows}
    assembled={}
    for split in ("dev","test"):
        assembled[split]=items=[]
        for m in manifest[split]:
            item=by_probe[m["probe_id"]]
            if item["pdf_sha256"]!=m["pdf_sha256"]:
                raise SystemExit(f"PDF version changed for {m['paper']}.")
            items.append(item)
    test_text=json.dumps(assembled["test"],ensure_ascii=False,indent=2)+"\n"
    if sha256(test_text.encode()).hexdigest()!=lock["test_input_sha256"]:
        raise SystemExit("Reconstructed test corpus differs from the frozen input.")
    args.out.mkdir()
    with (args.out/"manifest.json").open("xb") as f: f.write(manifest_bytes)
    for split,rows in assembled.items(): source.write(args.out/f"{split}.json",rows)


if __name__=="__main__":
    main()
