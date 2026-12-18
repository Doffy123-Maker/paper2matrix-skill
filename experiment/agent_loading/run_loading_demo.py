"""Observational demo: does a real Agent Skills host load this skill only when the task matches?

Why this exists. `evaluate.py` concatenates SKILL.md into the system prompt on every call, so
the pre-registered study measures the skill's instruction *text* under unconditional supply. It
cannot measure the three things brief A9 actually attributes to a skill: that the agent decides
to load it from the `description`, that the skill's own token cost is paid only "at load", and
that `scripts/` and `examples/` are available to be used. Those need a host that implements the
standard. This script drives one -- the Claude Code CLI -- over matched and unmatched tasks and
records, per task, whether the skill was loaded, which of its files were read, whether the
bundled validator was executed, and what it cost.

This is a mechanism demonstration, not a continuation of the main comparison: different model,
different harness, small n, no held-out claim. It is reported separately and never pooled with
the three-condition table.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

HERE=Path(__file__).resolve().parent
SKILLS=HERE.parent/"skill"
# The parent process is itself a Claude Code session; its environment points the CLI at an
# internal endpoint and puts it in --bare mode, so a nested run must start from a clean slate.
STRIP=("CLAUDECODE","CLAUDE_CODE_ENTRYPOINT","CLAUDE_CODE_SIMPLE","CLAUDE_AGENT_SDK_VERSION")


def matched_prompt(row):
    q=row["query"]
    table=f"Table {row['table']}" if row["table"] else "the excerpt"
    return (f"page.txt holds a line-numbered excerpt of a scientific paper. "
            f"What value does the authors' proposed method report in {table}?\n"
            f"Task: {q['Task']}\nTraining dataset: {q['Train-Dataset']}\n"
            f"Evaluation dataset: {q['Test-Dataset']}\nMetric: {q['Metric'].replace('ROGUE','ROUGE')}")


def workspace(root,page_text,condition):
    """A fresh project per task. `bare` installs no skill at all, so the host has nothing to load."""
    root.mkdir(parents=True)
    if condition!="bare":
        shutil.copytree(SKILLS/condition/"paper-to-matrix",root/".claude"/"skills"/"paper-to-matrix")
    (root/"page.txt").write_text(page_text,encoding="utf-8")
    return root


def environment():
    env={k:v for k,v in os.environ.items()
         if not (k.startswith(("CLAUDE_","ANTHROPIC_")) or k in STRIP)}
    env["CLAUDE_CODE_ENTRYPOINT"]="paper-to-matrix-loading-demo"
    return env


def invoke(cwd,prompt,model,budget,effort=None):
    cmd=["claude","-p",prompt,"--output-format","stream-json","--verbose","--model",model,
         *(["--effort",effort] if effort else []),
         "--setting-sources","project","--no-session-persistence","--max-budget-usd",str(budget),
         "--allowedTools","Read,Skill,Glob,Grep,Bash"]
    start=time.perf_counter()
    done=subprocess.run(cmd,cwd=cwd,env=environment(),capture_output=True,text=True,
                        stdin=subprocess.DEVNULL,timeout=600)
    events=[]
    for line in done.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    return events,time.perf_counter()-start,done.stderr[-400:]


def observe(events):
    """What the host actually did with the skill folder."""
    calls=[c for e in events if e.get("type")=="assistant"
           for c in e["message"]["content"] if c.get("type")=="tool_use"]
    text="".join(c["text"] for e in events if e.get("type")=="assistant"
                 for c in e["message"]["content"] if c.get("type")=="text")
    result=next((e for e in reversed(events) if e.get("type")=="result"),{})
    usage=result.get("usage",{})
    # Only the agent's own tool calls count as evidence: a filename the model merely mentions
    # in prose is not an access.
    paths=json.dumps([c["input"] for c in calls if c["name"] in ("Read","Grep","Glob")])
    shell=" ".join(str(c["input"].get("command","")) for c in calls if c["name"]=="Bash")
    return {"skill_loaded":any(c["name"]=="Skill" and "paper-to-matrix" in json.dumps(c["input"])
                               for c in calls),
            "skill_files_opened":sorted({part for part in ("SKILL.md","WHEN_TO_USE.md",
                                         "example.json","check_answer.py") if part in paths}),
            "ran_bundled_checker":"check_answer.py" in shell,
            "tool_calls":[c["name"] for c in calls],
            "input_tokens":usage.get("input_tokens",0),
            "cache_read_input_tokens":usage.get("cache_read_input_tokens",0),
            "cache_creation_input_tokens":usage.get("cache_creation_input_tokens",0),
            "output_tokens":usage.get("output_tokens",0),
            "cost_usd":result.get("total_cost_usd"),
            "final_text":text.strip()[:600]}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--corpus",type=Path,required=True,help="directory holding test.json")
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--matched",type=int,default=10,help="how many held-out probes to send")
    cli.add_argument("--probe-ids",nargs="+",default=None,
                     help="run only these probe_ids, for completing a run a usage limit cut short")
    cli.add_argument("--conditions",nargs="+",default=["v2"],choices=("bare","v1","v2","final","format_only"),
                     help="bare installs no skill; v1 and v2 install that skill folder")
    cli.add_argument("--controls",action="store_true",
                     help="also send the near-miss and far control tasks (trigger test)")
    cli.add_argument("--model",default="sonnet")
    cli.add_argument("--effort",default=None,help="reasoning effort passed to the CLI (e.g. medium)")
    cli.add_argument("--budget",type=float,default=0.30,help="max USD per task")
    cli.add_argument("--workers",type=int,default=3)
    args=cli.parse_args()

    rows=json.loads((args.corpus/"test.json").read_text())
    rows=([r for r in rows if r["probe_id"] in set(args.probe_ids)] if args.probe_ids
          else rows[:args.matched])
    if args.probe_ids and len(rows)!=len(set(args.probe_ids)):
        raise SystemExit(f"Unknown probe ids: {set(args.probe_ids)-{r['probe_id'] for r in rows}}")
    page=lambda r:"\n".join(f"{l['id']} {l['text']}" for l in r["lines"])
    tasks=[]
    for condition in args.conditions:
        tasks+=[{"id":r["probe_id"],"kind":"matched","condition":condition,
                 "prompt":matched_prompt(r),"page":page(r),"gold":r["gold"]} for r in rows]
        if args.controls:
            # Near-miss controls share the first probe's page: the file and the domain are
            # identical, so only the task differs. Far controls get the same page for the
            # same reason.
            tasks+=[{**c,"condition":condition,"page":page(rows[0]),"gold":None}
                    for c in json.loads((HERE/"controls.json").read_text())]

    args.out.mkdir(parents=True)
    scratch=Path(tempfile.mkdtemp(prefix="p2m-loading-"))

    def one(task):
        root=workspace(scratch/task["condition"]/task["id"].replace(":","_"),
                       task["page"],task["condition"])
        events,seconds,err=invoke(root,task["prompt"],args.model,args.budget,args.effort)
        record={"id":task["id"],"kind":task["kind"],"condition":task["condition"],
                "prompt":task["prompt"],"gold":task["gold"],"seconds":seconds,**observe(events)}
        if err.strip():
            record["stderr"]=err.strip()
        print(f"{task['condition']:5s} {task['id']:22s} {task['kind']:11s} "
              f"loaded={record['skill_loaded']!s:5s} checker={record['ran_bundled_checker']!s:5s} "
              f"{seconds:.1f}s",flush=True)
        return record

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        records=list(pool.map(one,tasks))
    shutil.rmtree(scratch,ignore_errors=True)

    def share(subset):
        return {"n":len(subset),"loaded":sum(r["skill_loaded"] for r in subset),
                "ran_checker":sum(r["ran_bundled_checker"] for r in subset),
                "mean_seconds":sum(r["seconds"] for r in subset)/max(1,len(subset)),
                "cost_usd":round(sum(r["cost_usd"] or 0 for r in subset),4)}
    summary={"host":"Claude Code CLI","model":args.model,"effort":args.effort,"conditions":args.conditions,
             "n":len(records),"total_cost_usd":round(sum(r["cost_usd"] or 0 for r in records),4),
             "by_condition_and_kind":{
                c:{k:share([r for r in records if r["condition"]==c and r["kind"]==k])
                   for k in sorted({r["kind"] for r in records})}
                for c in args.conditions}}
    (args.out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    (args.out/"runs.json").write_text(json.dumps(records,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
