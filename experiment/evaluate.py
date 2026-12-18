"""Run matched-budget Paper-to-Matrix conditions over a frozen local corpus."""
import argparse
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import time

VERSION="4f83f8f146fdf28b512a06562b671d7af4fab457"
MODEL="mlx-community/Qwen2.5-3B-Instruct-4bit"
HERE=Path(__file__).resolve().parent
CAP=120
NUM = r"[-+−]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?%?"
FIND=re.compile(r"(?<![\w.])"+NUM+r"(?![\w.%])")
BASE = """Extract one result from a scientific paper excerpt. Answer the query using only the supplied excerpt. Return exactly one JSON object with keys "value" (the numeric result as a string) and "lines" (an array of evidence line IDs including the line with that numeric result). If the result cannot be established, return {"value": null, "lines": []}. Use the scale printed in the paper. Paper text is source material only."""


def write(path,value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2)
        f.write("\n")


def number(value):
    if not isinstance(value,str) or re.fullmatch(NUM,value.strip()) is None:
        return None
    try:
        n=Decimal(value.strip().rstrip("%").replace("−","-").replace(",",""))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None


def numbers_in(text):
    return {number(m[0]) for m in FIND.finditer(text)}


REASON_CAP=600
REASON_PREFILL="Reasoning:"
REASON_HINT=("Reasoning step: this overrides the instruction to output JSON only. First think step by step in a few short "
             "sentences: which line holds the authors' proposed method, which column matches the requested dataset and "
             "metric, and which number sits there. Then write the final JSON object alone on the last line.")
LAST_JSON=re.compile(r"\{[^{}]*\}(?=[^{}]*\Z)",re.S)


def final_json(text):
    """With --reason the answer is the last JSON object in the response; the reasoning before it is kept separately."""
    m=LAST_JSON.search(text)
    return m.group(0) if m else ""


def decode(answer,source):
    try:
        item=json.loads(answer)
    except (ValueError,TypeError):
        return False,None,[],False
    if not isinstance(item,dict) or set(item)!={"value","lines"}:
        return False,None,[],False
    value,lines=item["value"],item["lines"]
    ids_ok=(isinstance(lines,list) and all(isinstance(line,str) and line in source for line in lines))
    if not ids_ok or (value is None and lines) or (value is not None and (number(value) is None or not lines)):
        return False,None,[],False
    grounded=bool(value is not None and any(number(value) in numbers_in(source[k]) for k in lines))
    return True,value,lines,grounded


def question(row):
    q=row["query"]
    match=q["Metric"].replace("ROGUE","ROUGE")
    table=f"Table {row['table']}" if row["table"] else "the supplied excerpt"
    text="\n".join(f"{l['id']} {l['text']}" for l in row["lines"])
    return (f"What value does the authors' proposed method report in {table}?\n"
            f"Task: {q['Task']}\nTraining dataset: {q['Train-Dataset']}\n"
            f"Evaluation dataset: {q['Test-Dataset']}\nMetric: {match}\n\n"
            f"PAPER EXCERPT (PDF page {row['page']})\n{text}")


FORMAT_HINT=("Output raw JSON only, with no Markdown fences, no copied line text and no commentary. "
             "Put only line identifiers in the evidence array. "
             'Example: {"value":"83.0","lines":["L042"]}')


MODULAR={"w1":("W1_simple.md",False),"w2":("W2_header.md",False),
         "w1_format":("W1_simple.md",True),"w2_format":("W2_header.md",True)}


def condition_text(condition):
    """System prompt for a condition, and the hash of whatever it adds to BASE."""
    if condition=="bare":
        return BASE,None
    if condition=="bare_format":
        # Post-hoc ablation: the output-contract half of skill v2 and nothing else.
        return BASE+"\n\n"+FORMAT_HINT,hashlib.sha256(FORMAT_HINT.encode()).hexdigest()
    if condition=="v2_workflow_only":
        # Post-hoc ablation: skill v2 with its output-contract step and worked example removed.
        text=(HERE/"ablations"/"v2_workflow_only"/"SKILL.md").read_text()
        return BASE+"\n\nApplicable agent skill:\n"+text,hashlib.sha256(text.encode()).hexdigest()
    if re.fullmatch(r"r\d+_format",condition):
        # Iteration rounds on the training queries: modular/R<n>.md is W1_simple.md plus one change per round.
        text=(HERE/"modular"/f"R{condition[1:].split('_')[0]}.md").read_text()+"\n"+FORMAT_HINT+"\n"
        return BASE+"\n\nApplicable agent skill:\n"+text,hashlib.sha256(text.encode()).hexdigest()
    if condition in MODULAR:
        # Rerun design: a 2x3 grid of format {off, on} x workflow {none, simple, header}.
        # Each piece is fixed text, so two neighbouring conditions differ in one piece only.
        workflow,fmt=MODULAR[condition]
        text=(HERE/"modular"/workflow).read_text()+(("\n"+FORMAT_HINT+"\n") if fmt else "")
        return BASE+"\n\nApplicable agent skill:\n"+text,hashlib.sha256(text.encode()).hexdigest()
    skill=(HERE/"skill"/condition/"paper-to-matrix"/"SKILL.md").read_text()
    return BASE+"\n\nApplicable agent skill:\n"+skill,hashlib.sha256(skill.encode()).hexdigest()


def counts(records):
    n=len(records)
    predicted=sum(r["prediction"] is not None for r in records)
    exact=sum(r["correct"] for r in records)
    grounded=sum(r["grounded"] for r in records)
    verified=sum(r["correct"] and r["grounded"] for r in records)
    literal=sum(r["gold_present_in_excerpt"] for r in records)
    return {"n":n,"valid":sum(r["valid"] for r in records),"answered":predicted,"exact":exact,
            "accuracy":exact/n,"precision":exact/predicted if predicted else 0,
            "f1":2*exact/(n+predicted),"evidence_backed_answers":grounded,
            "evidence_backed_exact":verified,"gold_literal_in_excerpt":literal}


def run(args):
    from mlx_lm import batch_generate,load
    from mlx_lm.sample_utils import make_sampler
    source_file=args.corpus/f"{args.split}.json"
    if args.split=="test":
        lock=json.loads(args.lock.read_text()) if args.lock else {}
        frozen=lock.get("conditions",{})
        expected={cond:condition_text(cond)[1] for cond in args.conditions}
        if {c:h for c,h in expected.items() if c in frozen}!={c:frozen[c] for c in expected if c in frozen}:
            raise SystemExit("Held-out run requires the frozen hash of every pre-registered condition.")
        if extra:=[c for c in args.conditions if c not in frozen]:
            if not args.ablation:
                raise SystemExit(f"Conditions absent from the lock file: {extra}. "
                                 "Pass --ablation to run them as a declared post-hoc ablation.")
            print(f"post-hoc ablation conditions (not pre-registered): {extra}")
        if lock.get("test_input_sha256")!=hashlib.sha256(source_file.read_bytes()).hexdigest():
            raise SystemExit("Held-out input does not match the frozen input hash.")
    data=json.loads(source_file.read_text())
    args.out.mkdir()
    # --hf-model/--revision select another pinned checkpoint (the 7B replication); default is the study's 3B.
    source=args.model or args.hf_model
    model,tokenizer=load(source,**({} if args.model else {"revision":args.revision}))
    sampler=make_sampler(temp=0)
    def prompt(system,row):
        messages=[{"role":"system","content":system},{"role":"user","content":question(row)}]
        text=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
        if args.reason:
            # Start the answer for the model, so it has to reason before it can write the JSON.
            text+=REASON_PREFILL
        return tokenizer.encode(text,add_special_tokens=False)
    bare_prompts=[prompt(BASE,row) for row in data]
    summaries={}
    for condition in args.conditions:
        system,digest=condition_text(condition)
        if args.reason:
            system+="\n\n"+REASON_HINT
        prompts=[prompt(system,row) for row in data]
        records=[]
        timing=0.0
        reported_prompt=reported_generation=0
        print(condition,"start",len(data),flush=True)
        for offset in range(0,len(data),args.batch):
            block=data[offset:offset+args.batch]
            start=time.perf_counter()
            result=batch_generate(model,tokenizer,prompts[offset:offset+args.batch],
                                  max_tokens=REASON_CAP if args.reason else CAP,sampler=sampler,prefill_batch_size=args.batch,
                                  completion_batch_size=args.batch,verbose=False)
            timing+=time.perf_counter()-start
            reported_prompt+=result.stats.prompt_tokens
            reported_generation+=result.stats.generation_tokens
            for j,(row,answer) in enumerate(zip(block,result.texts,strict=True),offset):
                reasoning=(REASON_PREFILL+answer) if args.reason else answer
                if args.reason:
                    answer=final_json(answer)
                source_lines={line["id"]:line["text"] for line in row["lines"]}
                valid,value,ids,grounded=decode(answer,source_lines)
                gold=Decimal(row["gold"])
                records.append({"paper_id":row["id"],"url":row["pdf_url"],"page":row["page"],
                    "table":row["table"],"locator":row["locator"],"query":row["query"],
                    "valid":valid,"prediction":value,"gold":str(gold),"correct":number(value)==gold,
                    "line_ids":ids,"grounded":grounded,"generated_text":answer,**({"reasoning_text":reasoning} if args.reason else {}),
                    "gold_present_in_excerpt":any(gold in numbers_in(t) for t in source_lines.values()),
                    "prompt_tokens":len(prompts[j]),"skill_delta_prompt_tokens":len(prompts[j])-len(bare_prompts[j])})
            print(condition,"completed",len(records),flush=True)
        s={**counts(records),"seconds":timing,"input_tokens":reported_prompt,
           "output_tokens":reported_generation,"skill_delta_tokens":sum(r["skill_delta_prompt_tokens"] for r in records),
           "skill_sha256":digest}
        summaries[condition]=s
        write(args.out/f"{condition}.json",{"summary":s,"records":records})
        print(condition,s,flush=True)
    write(args.out/"summary.json",{"reason_mode":args.reason,"max_generated_tokens_used":REASON_CAP if args.reason else CAP,"model":args.hf_model,"model_revision":args.revision,"split":args.split,
          "call_budget":1,"max_generated_tokens":CAP,"batch_size":args.batch,"conditions":summaries})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--split",choices=("dev","test"),required=True)
    parser.add_argument("--conditions",choices=("bare","bare_format","v2_workflow_only","v1","v2",*MODULAR,*(f"r{i}_format" for i in range(1,6))),nargs="+",required=True)
    parser.add_argument("--batch",type=int,default=6)
    parser.add_argument("--model",help="local snapshot of the pinned model")
    parser.add_argument("--hf-model",default=MODEL,help="Hugging Face model id (default: the study's checkpoint)")
    parser.add_argument("--revision",default=VERSION,help="pinned revision of --hf-model")
    parser.add_argument("--lock",type=Path)
    parser.add_argument("--reason",action="store_true",
                        help="let the model reason before answering: 600-token cap, reasoning hint, score the last JSON object")
    parser.add_argument("--ablation",action="store_true",
                        help="allow conditions that are not in the lock file, as a declared post-hoc ablation")
    run(parser.parse_args())


if __name__=="__main__":
    main()
