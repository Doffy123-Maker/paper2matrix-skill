"""Contamination check: ask for the same held-out values with no paper excerpt supplied.

A correct answer here cannot have been read off the page, so it is either recall of the
published paper or a lucky guess. Post-hoc ablation; it does not touch the frozen conditions.
"""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
import time

from evaluate import CAP, MODEL, VERSION, number, write

HERE = Path(__file__).resolve().parent
FENCE = re.compile(r"\A\x60{3}(?:json)?\s*(.*?)\s*\x60{3}\Z", re.S | re.I)

SYSTEM = ('Answer one question about a published scientific paper from your own knowledge. '
          'No excerpt from the paper is supplied. Return exactly one JSON object with the single '
          'key "value": the numeric result as a string, or null if you do not know it. '
          'Use the scale printed in the paper. Do not guess.')


def ask(row):
    q = row["query"]
    return (f"What value does the authors' proposed method report in arXiv:{row['id']}?\n"
            f"Task: {q['Task']}\nTraining dataset: {q['Train-Dataset']}\n"
            f"Evaluation dataset: {q['Test-Dataset']}\nMetric: {q['Metric'].replace('ROGUE', 'ROUGE')}\n\n"
            "No paper excerpt is supplied. Answer only if you already know this published number.")


def recalled(text):
    """The value the model stated, read as leniently as the main diagnostic does."""
    match = FENCE.fullmatch(text.strip())
    try:
        item = json.loads(match[1] if match else text)
    except (ValueError, TypeError):
        return None
    value = item.get("value") if isinstance(item, dict) else None
    return number(re.sub(r"[\s*∗†‡]+$", "", value)) if isinstance(value, str) else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus", type=Path, required=True)
    p.add_argument("--split", choices=("dev", "test"), default="test")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--batch", type=int, default=6)
    p.add_argument("--model", help="local snapshot of the pinned model")
    args = p.parse_args()

    from mlx_lm import batch_generate, load
    from mlx_lm.sample_utils import make_sampler

    data = json.loads((args.corpus / f"{args.split}.json").read_text())
    model, tokenizer = load(args.model or MODEL, **({} if args.model else {"revision": VERSION}))
    sampler = make_sampler(temp=0.0)

    def prompt(row):
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": ask(row)}]
        return tokenizer.encode(tokenizer.apply_chat_template(messages, tokenize=False,
                                add_generation_prompt=True), add_special_tokens=False)

    prompts = [prompt(row) for row in data]
    records, timing = [], 0.0
    print("memory_probe start", len(data), flush=True)
    for offset in range(0, len(data), args.batch):
        block = data[offset:offset + args.batch]
        start = time.perf_counter()
        result = batch_generate(model, tokenizer, prompts[offset:offset + args.batch], max_tokens=CAP,
                                sampler=sampler, prefill_batch_size=args.batch,
                                completion_batch_size=args.batch, verbose=False)
        timing += time.perf_counter() - start
        for row, answer in zip(block, result.texts, strict=True):
            stated = recalled(answer)
            gold = Decimal(row["gold"])
            records.append({"paper_id": row["id"], "probe_id": row["probe_id"], "query": row["query"],
                            "gold": str(gold), "stated": str(stated) if stated is not None else None,
                            "correct_without_page": stated == gold, "generated_text": answer})
        print("memory_probe completed", len(records), flush=True)

    summary = {"model": MODEL, "model_revision": VERSION, "split": args.split, "call_budget": 1,
               "max_generated_tokens": CAP, "n": len(records),
               "answered": sum(r["stated"] is not None for r in records),
               "correct_without_page": sum(r["correct_without_page"] for r in records),
               "seconds": timing}
    args.out.mkdir(parents=True, exist_ok=True)
    write(args.out / "memory_probe.json", {"summary": summary, "records": records})
    write(args.out / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
