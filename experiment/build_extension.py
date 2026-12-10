"""Freeze an extension split from papers the original build could not download.

Seven papers were omitted from the frozen corpus because their PDF fetch failed
(six URLError, one HTTP 403), not because they were ineligible. Six are reachable
again. This script rebuilds exactly those papers with the same rules as
build_corpus.py and freezes them as a SEPARATE split.

It never touches dev.json or test.json. The original split's paper order is a hash
of the eligible set, so adding papers to it would reshuffle membership and could
move a development paper into the held-out set; the extension is therefore scored
on its own and never merged into the pre-registered comparison.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path

import corpus_utils as base
from build_corpus import record_rows

HERE = Path(__file__).resolve().parent


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--manifest", type=Path, default=HERE / "source_manifest.json")
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--annotations", type=Path)
    args = cli.parse_args()

    manifest_bytes = args.manifest.read_bytes()
    manifest = json.loads(manifest_bytes)
    frozen = {m["paper"] for split in ("dev", "test") for m in manifest[split]}
    retryable = [x["id"] for x in manifest["omitted"]
                 if "URLError" in x["reason"] or "TimeoutError" in x["reason"] or "HTTP" in x["reason"]]
    print(f"omitted for a fetch failure: {len(retryable)} -> {retryable}")

    raw = args.annotations.read_bytes() if args.annotations else base.read_url(base.URL)
    if hashlib.sha256(raw).hexdigest() != manifest["annotations_sha256"]:
        raise SystemExit("Annotation hash mismatch: the upstream release moved.")
    documents = json.loads(raw)

    wanted = [f"{paper}.pdf" for paper in retryable if paper not in frozen]
    with ThreadPoolExecutor(max_workers=3) as pool:
        entries = list(pool.map(record_rows, ((f, documents[f]) for f in sorted(wanted))))
    recovered = sorted(((paper, rows) for paper, rows, _ in entries if rows), key=lambda x: x[0])
    still_failing = [(paper, err) for paper, rows, err in entries if err]
    for paper, err in still_failing:
        print(f"  still unavailable: {paper}: {err}")

    rows = [row for _, group in recovered for row in group]
    if not rows:
        raise SystemExit("No papers recovered.")
    assert not ({r["id"] for r in rows} & frozen), "extension overlaps the frozen split"

    args.out.mkdir(parents=True)
    base.write(args.out / "test.json", rows)
    text = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    extension_manifest = {
        "role": "extension split, frozen separately from the pre-registered dev/test split",
        "revision": base.REV, "annotations_sha256": manifest["annotations_sha256"], "seed": base.SEED,
        "recovered_papers": len(recovered), "probes": len(rows),
        "still_unavailable": [{"id": p, "reason": e} for p, e in still_failing],
        "papers": [{"paper": r["id"], "probe_id": r["probe_id"], "pdf_sha256": r["pdf_sha256"],
                    "locator": r["locator"]} for r in rows]}
    base.write(args.out / "extension_manifest.json", extension_manifest)
    base.write(args.out / "extension_lock.json", {
        "conditions": json.loads((HERE / "locked_conditions.json").read_text())["conditions"],
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "test_input_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "model_revision": json.loads((HERE / "locked_conditions.json").read_text())["model_revision"],
        "run_after_development": True})
    print(f"extension: {len(rows)} probes across {len(recovered)} papers")


if __name__ == "__main__":
    main()
