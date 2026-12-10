"""Run one experimental condition over a split (or one PDF) and log one trace line per paper and seed."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import anthropic
import jsonschema
import yaml
from dotenv import load_dotenv
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
CONDITIONS = ("bare", "skill_v1", "skill_v2")
NO_SKILLS_BLOCK = "(none)"

TOOLS = [
    {
        "name": "read_skill_file",
        "description": (
            "Read a text file from inside one of the available skill folders, e.g. its SKILL.md, "
            "a reference document or a worked example. `path` is relative to the skill folder."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "skill": {"type": "string", "description": "Skill name as listed in <available_skills>"},
                "path": {"type": "string", "description": "File path relative to the skill folder, e.g. SKILL.md"},
            },
            "required": ["skill", "path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_skill_script",
        "description": (
            "Run a script from the scripts/ folder of one of the available skills. It runs in a working "
            "directory that contains paper.txt (and paper.pdf when available). Returns the exit code, "
            "stdout and stderr."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "skill": {"type": "string", "description": "Skill name as listed in <available_skills>"},
                "script": {"type": "string", "description": "Script path relative to the skill's scripts/ folder"},
                "args": {"type": "array", "items": {"type": "string"}, "description": "Command-line arguments"},
            },
            "required": ["skill", "script", "args"],
            "additionalProperties": False,
        },
    },
]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def load_config(path: Path | str = ROOT / "config.yaml") -> dict:
    """A config may name a `base` file (relative to itself) and override only the keys that differ."""
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    base = cfg.pop("base", None)
    return _merge(load_config(path.parent / base), cfg) if base else cfg


def load_papers(split: str) -> list[dict]:
    path = ROOT / "data" / "splits" / f"{split}.json"
    if not path.exists():
        sys.exit(
            f"Split file not found: {path}\n"
            "Freeze the splits first with scripts/collect_arxiv.py, or pass --pdf <path> to run one file."
        )
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    entries = data["papers"] if isinstance(data, dict) else data
    papers = []
    for e in entries:
        paper_id = (e.get("arxiv_id") or e["id"]) + e.get("version", "")
        pdf = Path(e["pdf_path"]) if e.get("pdf_path") else ROOT / "data" / "raw" / "pdfs" / f"{paper_id}.pdf"
        if not pdf.is_absolute():
            pdf = ROOT / pdf
        papers.append({"paper_id": paper_id, "pdf": pdf, "expected_sha256": e.get("sha256")})
    return papers


def pdf_to_text(pdf: Path) -> str:
    reader = PdfReader(str(pdf))
    pages = [f"[page {i}]\n{page.extract_text() or ''}" for i, page in enumerate(reader.pages, start=1)]
    return "\n\n".join(pages)


# ---------- skills ----------

def read_frontmatter(skill_md: Path) -> dict:
    text = skill_md.read_text(encoding="utf-8")
    m = re.match(r"---\s*\n(.*?)\n---\s*\n", text, flags=re.DOTALL)
    if not m:
        raise ValueError(f"{skill_md}: no YAML frontmatter")
    meta = yaml.safe_load(m.group(1)) or {}
    if not meta.get("name") or not meta.get("description"):
        raise ValueError(f"{skill_md}: frontmatter needs `name` and `description`")
    return meta


def discover_skills(skills_root: Path | None) -> dict[str, dict]:
    """Every direct subfolder of skills_root that holds a SKILL.md is one skill, keyed by its frontmatter name."""
    skills = {}
    if skills_root is None:
        return skills
    for skill_md in sorted(skills_root.glob("*/SKILL.md")):
        meta = read_frontmatter(skill_md)
        skills[meta["name"]] = {
            "name": meta["name"],
            "description": meta["description"],
            "dir": skill_md.parent.resolve(),
            "skill_md_sha256": hashlib.sha256(skill_md.read_bytes()).hexdigest(),
        }
    return skills


def skills_block(skills: dict[str, dict]) -> str:
    if not skills:
        return NO_SKILLS_BLOCK
    return "\n".join(
        f"<skill>\n<name>{s['name']}</name>\n<description>{s['description']}</description>\n</skill>"
        for s in skills.values()
    )


def skills_root_for(cfg: dict, condition: str) -> Path | None:
    rel = cfg["harness"]["skill_dirs"].get(condition)
    if rel is None:
        return None
    root = ROOT / rel
    if not any(root.glob("*/SKILL.md")):
        sys.exit(f"Condition '{condition}': no skill folder with a SKILL.md under {root}")
    return root


def build_system_prompt(cfg: dict, skills: dict[str, dict]) -> tuple[str, Path]:
    prompt_path = ROOT / cfg["harness"]["prompt_file"]
    schema_text = (ROOT / "eval" / "schema.json").read_text(encoding="utf-8").strip()
    template = prompt_path.read_text(encoding="utf-8")
    return template.replace("{{SCHEMA}}", schema_text).replace("{{SKILLS}}", skills_block(skills)), prompt_path


# ---------- tools ----------

def truncate(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    return text[:limit] + f"\n[truncated: {len(text) - limit} more characters]", True


def inside(path: Path, root: Path) -> bool:
    return path == root or path.is_relative_to(root)


def tool_read_skill_file(skills: dict, inp: dict, limit: int) -> tuple[str, bool]:
    skill = skills.get(inp.get("skill"))
    if skill is None:
        return f"Error: unknown skill {inp.get('skill')!r}. Available skills: {sorted(skills) or 'none'}", True
    target = (skill["dir"] / str(inp.get("path", ""))).resolve()
    if not inside(target, skill["dir"]):
        return "Error: path is outside the skill folder", True
    if not target.is_file():
        return f"Error: no such file in skill {skill['name']!r}: {inp.get('path')}", True
    return truncate(target.read_text(encoding="utf-8", errors="replace"), limit)[0], False


def tool_run_skill_script(skills: dict, inp: dict, workdir: Path, timeout_s: float, limit: int) -> tuple[str, bool]:
    skill = skills.get(inp.get("skill"))
    if skill is None:
        return f"Error: unknown skill {inp.get('skill')!r}. Available skills: {sorted(skills) or 'none'}", True
    scripts_dir = (skill["dir"] / "scripts").resolve()
    script = (scripts_dir / str(inp.get("script", ""))).resolve()
    if not inside(script, scripts_dir) or script == scripts_dir:
        return "Error: script must be a file inside the skill's scripts/ folder", True
    if not script.is_file():
        return f"Error: no such script in skill {skill['name']!r}: {inp.get('script')}", True
    args = inp.get("args", [])
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        return "Error: args must be a list of strings", True
    if script.suffix == ".py":
        cmd = [sys.executable, str(script), *args]
    elif script.suffix == ".sh":
        cmd = ["bash", str(script), *args]
    else:
        return "Error: only .py and .sh scripts can be run", True
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC")}
    try:
        proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return f"Error: script timed out after {timeout_s} s", True
    out = f"exit_code: {proc.returncode}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    return truncate(out, limit)[0], proc.returncode != 0


def execute_tool(name: str, inp: dict, skills: dict, workdir: Path, hcfg: dict) -> tuple[str, bool]:
    limit = hcfg["tool_output_max_chars"]
    if name == "read_skill_file":
        return tool_read_skill_file(skills, inp, limit)
    if name == "run_skill_script":
        return tool_run_skill_script(skills, inp, workdir, hcfg["script_timeout_s"], limit)
    return f"Error: unknown tool {name!r}", True


# ---------- model loop ----------

def build_request(cfg: dict, system_prompt: str, messages: list) -> dict:
    return {
        "model": cfg["model"]["id"],
        "max_tokens": cfg["budget"]["max_output_tokens"],
        "thinking": {"type": cfg["model"]["thinking"]},
        "output_config": {"effort": cfg["model"]["reasoning_effort"]},
        "system": system_prompt,
        "tools": TOOLS,
        "messages": messages,
    }


def first_user_message(paper_id: str, paper_text: str) -> dict:
    return {"role": "user", "content": f"arXiv ID: {paper_id}\n\n<paper>\n{paper_text}\n</paper>"}


def parse_output(text: str, validator: jsonschema.Draft202012Validator) -> dict:
    stripped = text.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", stripped, flags=re.DOTALL)
    if fence:
        stripped = fence.group(1)
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError as e:
        return {"parsed": None, "parse_error": str(e), "schema_valid": False, "schema_errors": []}
    errors = [f"{'/'.join(map(str, err.absolute_path)) or '<root>'}: {err.message}" for err in validator.iter_errors(parsed)]
    return {"parsed": parsed, "parse_error": None, "schema_valid": not errors, "schema_errors": errors}


def usage_dict(usage) -> dict:
    return {
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0,
        "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
    }


def call_model(client, request: dict) -> tuple[object | None, str | None, float]:
    start = time.monotonic()
    try:
        response = client.messages.create(**request)
    except anthropic.RateLimitError as e:
        return None, f"rate_limit: {e.message}", time.monotonic() - start
    except anthropic.APIStatusError as e:
        return None, f"api_status_{e.status_code}: {e.message}", time.monotonic() - start
    except anthropic.APIConnectionError as e:
        return None, f"connection: {e}", time.monotonic() - start
    return response, None, time.monotonic() - start


def run_loop(client, cfg: dict, system_prompt: str, skills: dict, paper_id: str, paper_text: str,
             pdf: Path | None) -> dict:
    """Run the tool loop for one paper until the model ends its turn, errors, or hits max_turns."""
    hcfg = cfg["harness"]
    messages = [first_user_message(paper_id, paper_text)]
    turns = []
    final_text, stop, error = "", None, None
    with tempfile.TemporaryDirectory(prefix="p2m_run_") as tmp:
        workdir = Path(tmp)
        (workdir / "paper.txt").write_text(paper_text, encoding="utf-8")
        if pdf is not None and pdf.is_file():
            shutil.copyfile(pdf, workdir / "paper.pdf")
        for turn_no in range(1, hcfg["max_turns"] + 1):
            response, error, latency = call_model(client, build_request(cfg, system_prompt, messages))
            if error:
                turns.append({"turn": turn_no, "error": error, "latency_s": latency})
                stop = "error"
                break
            text = "".join(b.text for b in response.content if b.type == "text")
            turn = {
                "turn": turn_no,
                "request_id": getattr(response, "_request_id", None),
                "response_model": response.model,
                "stop_reason": response.stop_reason,
                "latency_s": latency,
                "usage": usage_dict(response.usage),
                "text": text,
                "tool_calls": [],
            }
            turns.append(turn)
            # Append the full content (thinking blocks included) so the next request continues the same turn.
            messages.append({"role": "assistant", "content": response.content})
            stop = response.stop_reason
            if stop == "tool_use":
                results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    result, is_error = execute_tool(block.name, block.input, skills, workdir, hcfg)
                    turn["tool_calls"].append({
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                        "is_error": is_error,
                        "result_chars": len(result),
                        "result_sha256": sha256_text(result),
                        "result_preview": result[:300],
                        "_result": result,  # removed before writing the trace; used for token accounting
                    })
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": result,
                                    **({"is_error": True} if is_error else {})})
                messages.append({"role": "user", "content": results})
                continue
            if stop == "pause_turn":
                continue
            final_text = text
            break
        else:
            stop = "max_turns"
    return {"turns": turns, "final_text": final_text, "final_stop_reason": stop, "error": error}


# ---------- token accounting ----------

class TokenCounter:
    """Counts tokens of a text with the count_tokens endpoint, as the difference from a one-character message."""

    def __init__(self, client, model: str):
        self.client, self.model = client, model
        self.base = self._count(".")

    def _count(self, text: str, system: str | None = None) -> int:
        kwargs = {"system": system} if system is not None else {}
        return self.client.messages.count_tokens(
            model=self.model, messages=[{"role": "user", "content": text}], **kwargs).input_tokens

    def text(self, text: str) -> int:
        return max(0, self._count(text) - self.base)

    def system_delta(self, system_a: str, system_b: str) -> int:
        return max(0, self._count(".", system_a) - self._count(".", system_b))


def token_accounting(loop: dict, listing_tokens: int | None, listing_chars: int, counter: TokenCounter | None) -> dict:
    """Split one paper's tokens into skill-load and task tokens.

    Skill-load = the skill listing in the system prompt + every read_skill_file result.
    `*_once` counts each piece one time; `*_billed` multiplies by the number of requests that re-sent it
    (the listing is in every request; a tool result is re-sent in every request after the one that asked for it).
    """
    n_calls = sum(1 for t in loop["turns"] if "usage" in t)
    total_in = sum(t["usage"]["input_tokens"] + t["usage"]["cache_creation_input_tokens"]
                   + t["usage"]["cache_read_input_tokens"] for t in loop["turns"] if "usage" in t)
    total_out = sum(t["usage"]["output_tokens"] for t in loop["turns"] if "usage" in t)
    acc = {
        "method": "count_tokens" if counter else "chars_only",
        "n_calls": n_calls,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "skill_listing_chars": listing_chars,
        "skill_file_chars": 0,
        "script_output_chars": 0,
        "skill_listing_tokens": listing_tokens,
        "skill_file_tokens_once": 0 if counter else None,
        "script_output_tokens_once": 0 if counter else None,
        "skill_load_tokens_once": None,
        "skill_load_tokens_billed": None,
        "task_input_tokens_billed": None,
    }
    file_billed = 0
    for t in loop["turns"]:
        for call in t.get("tool_calls", []):
            result = call["_result"]
            resends = n_calls - t["turn"]
            if call["name"] == "read_skill_file" and not call["is_error"]:
                acc["skill_file_chars"] += len(result)
                if counter:
                    k = counter.text(result)
                    call["result_tokens"] = k
                    acc["skill_file_tokens_once"] += k
                    file_billed += k * resends
            elif call["name"] == "run_skill_script":
                acc["script_output_chars"] += len(result)
                if counter:
                    k = counter.text(result)
                    call["result_tokens"] = k
                    acc["script_output_tokens_once"] += k
    if counter:
        acc["skill_load_tokens_once"] = listing_tokens + acc["skill_file_tokens_once"]
        acc["skill_load_tokens_billed"] = listing_tokens * n_calls + file_billed
        acc["task_input_tokens_billed"] = total_in - acc["skill_load_tokens_billed"]
    return acc


# ---------- main ----------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--condition", choices=CONDITIONS, default="bare")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--split", choices=("dev", "heldout"), default="dev",
                     help="dev by default; held-out papers are read only when asked for explicitly")
    src.add_argument("--pdf", type=Path, help="run a single PDF instead of a split")
    ap.add_argument("--seeds", type=int, nargs="+", help="repeat indices (default: run.seeds in config.yaml)")
    ap.add_argument("--limit", type=int, help="only the first N papers of the split")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--traces-dir", type=Path, default=ROOT / "traces")
    ap.add_argument("--dry-run", action="store_true", help="build and log the first request without calling the API")
    ap.add_argument("--config", type=Path, default=ROOT / "config.yaml",
                    help="config.yaml (Haiku, main experiment) or config.sonnet.yaml (second model)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.condition not in cfg["run"]["conditions"]:
        sys.exit(f"Condition '{args.condition}' is not part of {args.config.name} (run.conditions: {cfg['run']['conditions']})")
    skills = discover_skills(skills_root_for(cfg, args.condition))
    system_prompt, prompt_path = build_system_prompt(cfg, skills)
    bare_system, _ = build_system_prompt(cfg, {})
    listing_chars = len(skills_block(skills)) - len(NO_SKILLS_BLOCK)
    validator = jsonschema.Draft202012Validator(json.loads((ROOT / "eval" / "schema.json").read_text(encoding="utf-8")))

    if args.pdf:
        papers = [{"paper_id": args.pdf.stem, "pdf": args.pdf.resolve(), "expected_sha256": None}]
        split_name = "single_pdf"
    else:
        papers = load_papers(args.split)
        split_name = args.split
    if args.limit:
        papers = papers[: args.limit]
    seeds = args.seeds if args.seeds is not None else cfg["run"]["seeds"]

    run_id = args.run_id or f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{uuid.uuid4().hex[:6]}"
    out_path = args.traces_dir / cfg["model"]["id"] / args.condition / f"{run_id}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    client, counter, listing_tokens = None, None, None
    if not args.dry_run:
        load_dotenv(ROOT / ".env")
        client = anthropic.Anthropic(max_retries=cfg["harness"]["max_retries"])
        counter = TokenCounter(client, cfg["model"]["id"])
        listing_tokens = counter.system_delta(system_prompt, bare_system) if skills else 0

    with open(out_path, "a", encoding="utf-8") as out:
        for paper in papers:
            pdf_sha = hashlib.sha256(paper["pdf"].read_bytes()).hexdigest()
            if paper["expected_sha256"] and pdf_sha != paper["expected_sha256"]:
                sys.exit(f"{paper['paper_id']}: PDF hash does not match the frozen split")
            paper_text = pdf_to_text(paper["pdf"])
            for seed in seeds:
                record = {
                    "run_id": run_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "condition": args.condition,
                    "split": split_name,
                    "paper_id": paper["paper_id"],
                    "seed": seed,
                    "dry_run": args.dry_run,
                    "config": str(args.config.resolve().relative_to(ROOT)) if args.config.resolve().is_relative_to(ROOT) else str(args.config),
                    "model": cfg["model"]["id"],
                    "effort": cfg["model"]["reasoning_effort"],
                    "thinking": cfg["model"]["thinking"],
                    "max_tokens": cfg["budget"]["max_output_tokens"],
                    "max_turns": cfg["harness"]["max_turns"],
                    "prompt_path": str(prompt_path.relative_to(ROOT)),
                    "system_prompt_sha256": sha256_text(system_prompt),
                    "skills": [{"name": s["name"], "dir": str(s["dir"].relative_to(ROOT)) if s["dir"].is_relative_to(ROOT) else str(s["dir"]),
                                "skill_md_sha256": s["skill_md_sha256"]} for s in skills.values()],
                    "pdf_sha256": pdf_sha,
                    "paper_text_sha256": sha256_text(paper_text),
                    "paper_text_chars": len(paper_text),
                }
                if args.dry_run:
                    record["request"] = build_request(cfg, system_prompt, [first_user_message(paper["paper_id"], paper_text)])
                    record["token_accounting"] = {"method": "chars_only", "skill_listing_chars": listing_chars}
                else:
                    loop = run_loop(client, cfg, system_prompt, skills, paper["paper_id"], paper_text, paper["pdf"])
                    record["token_accounting"] = token_accounting(loop, listing_tokens, listing_chars, counter)
                    record.update(finish_record(loop, validator))
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                status = "dry-run" if args.dry_run else (record.get("error") or
                                                         f"{record['final_stop_reason']}, turns={record['n_turns']}, schema_valid={record.get('schema_valid')}")
                print(f"{paper['paper_id']} seed={seed}: {status}")

    print(f"trace: {out_path}")


def finish_record(loop: dict, validator) -> dict:
    """Trace fields from a finished loop; tool results are kept as hash + size + preview, not in full."""
    for t in loop["turns"]:
        for call in t.get("tool_calls", []):
            call.pop("_result", None)
    usage = {k: sum(t["usage"][k] for t in loop["turns"] if "usage" in t)
             for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
    rec = {
        "turns": loop["turns"],
        "n_turns": len(loop["turns"]),
        "n_tool_calls": sum(len(t.get("tool_calls", [])) for t in loop["turns"]),
        "final_stop_reason": loop["final_stop_reason"],
        "hit_max_turns": loop["final_stop_reason"] == "max_turns",
        "error": loop["error"],
        "usage": usage,
        "latency_s": sum(t["latency_s"] for t in loop["turns"]),
        "raw_output": loop["final_text"],
    }
    if loop["error"] is None and loop["final_stop_reason"] not in ("max_turns",):
        rec.update(parse_output(loop["final_text"], validator))
    else:
        rec.update({"parsed": None, "parse_error": f"no final answer ({loop['final_stop_reason']})",
                    "schema_valid": False, "schema_errors": []})
    return rec


if __name__ == "__main__":
    main()
