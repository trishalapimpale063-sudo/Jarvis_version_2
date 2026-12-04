"""Standalone CLI. Paths and network grants come exclusively from operator flags."""

import argparse
import asyncio
import json
from pathlib import Path
import sqlite3
from contextlib import closing
import stat
import sys
import uuid

from . import __version__, execute_task
from .documents import FORMATS, CURRICULA
from .gateway import MockGateway, OllamaGateway, OpenAICompatibleGateway
from .memory import ScopedMemory
from .registry import REGISTRY
from .schemas import ExecutionContext, strict_json
from .teaching import MODES


def parser():
    p = argparse.ArgumentParser(prog="athena", description="ATHENA academic specialist")
    p.add_argument("--query")
    p.add_argument("--topic")
    p.add_argument("--subject")
    p.add_argument("--curriculum")
    p.add_argument("--mode", choices=(*MODES, "documents"), default="mastery")
    p.add_argument("--tool", choices=sorted(REGISTRY))
    p.add_argument("--inputs", type=strict_json, default={})
    p.add_argument("--json", action="store_true")
    p.add_argument("--interactive", action="store_true")
    p.add_argument("--health", action="store_true")
    p.add_argument("--list-tools", action="store_true")
    p.add_argument("--diagnostics", choices=("provider", "knowledge"))
    p.add_argument("--evaluate", action="store_true")
    p.add_argument("--mock", action="store_true")
    p.add_argument("--provider", choices=("ollama", "compatible"))
    p.add_argument("--allow-remote", action="store_true")
    p.add_argument("--model")
    p.add_argument("--depth", choices=("standard", "deep"), default="standard")
    p.add_argument(
        "--workspace",
        type=Path,
        help="Approve immediate supported regular files in this directory for local reading.",
    )
    p.add_argument(
        "--image",
        type=Path,
        help="Explicitly approve sending this image to the selected gateway for transcription.",
    )
    p.add_argument("--catalog", type=Path, help="Load approved JSON curriculum metadata for this session.")
    p.add_argument("--profile-db", type=Path)
    p.add_argument("--profile-id")
    p.add_argument("--retain", action="store_true")
    p.add_argument("--learn-from-profile", action="store_true")
    p.add_argument("--active-assessment", action="store_true")
    return p


def snapshot(path, limit):
    s = path.lstat()
    if (
        not stat.S_ISREG(s.st_mode)
        or getattr(s, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        or s.st_size > limit
    ):
        raise ValueError("Approved snapshot must be a regular file within the size limit.")
    with path.open("rb") as f:
        blob = f.read(limit + 1)
    if len(blob) > limit:
        raise ValueError("File exceeded snapshot limit.")
    return blob


def local_files(path):
    if not path:
        return {}
    if path.is_symlink() or path.is_junction():
        raise ValueError("Select the original educational workspace.")
    root = path.resolve(strict=True)
    files = {}
    total = 0
    for f in sorted(root.iterdir()):
        if f.suffix.lower() in FORMATS and not f.is_symlink() and not f.is_junction() and f.is_file():
            if f.resolve().parent != root:
                raise ValueError("File escaped the approved workspace.")
            blob = snapshot(f, 2_000_000)
            total += len(blob)
            if total > 6_000_000 or len(files) >= 12:
                raise ValueError("Use up to 12 files totaling at most 6 MB.")
            files[f.name] = blob
    return files


def health():
    from importlib.metadata import version, PackageNotFoundError

    def installed(lib):
        try:
            return version(lib)
        except PackageNotFoundError:
            return None

    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("create virtual table ft using fts5(text)")
    return {
        "agent_id": "athena",
        "version": __version__,
        "protocol": "1.0",
        "python": sys.version.split()[0],
        "tools": len(REGISTRY),
        "sqlite_fts5": True,
        "dependencies": {k: installed(k) for k in ("sympy", "jsonschema", "defusedxml", "pypdf")},
        "default_model_calls": 0,
    }


def show(r, structured):
    if structured:
        print(json.dumps(r.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(r.summary)
        for f in r.findings:
            if f["text"] != r.summary:
                print(" • " + f["text"])
        for row in r.calculations:
            data = row["inputs"]
            if row["name"] == "practice" and data.get("options"):
                print("Options: " + ", ".join(data["options"]))
            elif row["name"] in (
                "document_search",
                "profile",
                "study_plan",
                "revision",
                "formula_registry",
                "algorithm_trace",
                "assessment",
                "curriculum",
                "image_read",
                "practice_exam",
                "fact_check",
                "statistics",
            ):
                print(json.dumps(data, ensure_ascii=False, indent=2))
        for s in r.assumptions + r.limitations:
            print(" • " + s)
        for s in r.suggested_next_steps:
            print(s.get("agent_id", "") + " " + s["objective"])


async def run(args):
    if args.health or args.diagnostics == "knowledge":
        data = health()
        if args.diagnostics:
            data.update(curricula=CURRICULA, documents=list(local_files(args.workspace)))
        print(json.dumps(data, indent=2))
        return 0
    if args.list_tools:
        print(json.dumps([t.describe() for t in REGISTRY.values()], indent=2))
        return 0
    gateway = MockGateway() if args.mock else None
    if args.provider == "ollama":
        gateway = OllamaGateway(model=args.model)
    if args.provider == "compatible":
        gateway = OpenAICompatibleGateway(model=args.model, allow_remote=args.allow_remote)
    if args.diagnostics == "provider":
        if hasattr(gateway, "diagnostics"):
            try:
                data = await gateway.diagnostics()
            except (OSError, ValueError, KeyError):
                data = {"reachable": False, "provider": args.provider}
        else:
            data = {"provider": "mock" if gateway else "offline", "external_calls": 0}
        print(json.dumps(data))
        return int(data.get("reachable") is False)
    if args.evaluate:
        from .evaluation import evaluate

        data = await evaluate()
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return int(bool(data["failed"]))
    files = local_files(args.workspace)
    perms = set()
    if args.workspace:
        perms.add("file_read")
    if args.image:
        if not gateway:
            raise ValueError("--image requires an explicitly selected provider or mock fixture.")
        perms.update(("image_upload", "file_read"))
        files[args.image.name] = snapshot(args.image, 1_000_000)
        args.tool, args.inputs = "image_read", {"file": args.image.name}
    if gateway:
        perms.add("model_use")
    memory = None
    if args.profile_db or args.profile_id or args.retain or args.learn_from_profile:
        if not args.profile_db or not args.profile_id:
            raise ValueError("Provide --profile-db and --profile-id to enable scoped memory.")
        memory = ScopedMemory(args.profile_db)
        perms.update(("memory_read", "memory_write"))
    from .curriculum import imported

    extra = tuple(imported(snapshot(args.catalog, 300_000))) if args.catalog else ()
    host = ExecutionContext(
        curriculum_records=extra,
        allowed_tools=frozenset(REGISTRY),
        permissions=frozenset(perms),
        files=files,
        model=args.model,
        memory=memory,
        approved_memory_ids=frozenset([args.profile_id]) if memory else frozenset(),
        active_assessment=args.active_assessment,
    )
    state = {}

    async def ask(q, extra=None):
        conf = {"mode": args.mode, "use_model": bool(gateway), "depth": args.depth, **state}
        for k in ("topic", "subject", "curriculum"):
            if v := getattr(args, k):
                conf[k] = v
        if args.tool:
            conf.update(tool=args.tool, inputs=args.inputs)
        elif args.mode == "documents" and args.inputs:
            conf["search"] = args.inputs
        if args.learn_from_profile:
            conf["learn_from"] = args.profile_id
        if args.retain:
            conf["retain_in"] = args.profile_id
        if extra:
            conf.update(extra)
        req = {
            "task_id": uuid.uuid4().hex,
            "agent_id": "athena",
            "protocol_version": "1.0",
            "query": q,
            "objective": q,
            "allowed_tools": list(REGISTRY),
            "context": conf,
            "max_model_calls": 2 if gateway else 0,
        }
        return await execute_task(req, host, gateway)

    if args.interactive:
        from .routing import CONFUSION
        from time import monotonic

        print("ATHENA tutoring. Type /quit to finish. Use /answer VALUE after a practice question.")
        last_topic, ticket, attempt = None, None, 0
        while True:
            try:
                q = input("You > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if q.lower() in ("/quit", "exit", "quit"):
                break
            if not q:
                continue
            extra = {}
            if CONFUSION.search(q) and last_topic:
                attempt += 1
                extra.update(topic=last_topic, attempt=attempt, confused=True, mode="mastery")
            elif q.startswith("/answer ") and ticket:
                response = q[8:].strip()
                unit = next((u for u in ("N*m", "mol") if response.endswith(" " + u)), None)
                if unit:
                    response = response[: -len(unit)].strip()
                extra = {
                    "tool": "assessment",
                    "inputs": {
                        "ticket": ticket,
                        "response": response,
                        **({"unit": unit} if unit else {}),
                    },
                }
            r = await ask(q, extra)
            if r.calculations and r.calculations[0]["name"] == "practice_exam":
                exam = r.calculations[0]["inputs"]
                deadline = monotonic() + 60 * exam["time_limit_minutes"]
                correct = 0
                completed = 0
                print(r.summary + " Enter A, B, C or D. Type /quit to finish early.")
                for question in exam["questions"]:
                    if monotonic() >= deadline:
                        break
                    print(question["prompt"])
                    for letter, option in zip("ABCD", question["options"]):
                        print(f"  {letter}. {option}")
                    try:
                        entry = input("Answer > ").strip()
                    except (EOFError, KeyboardInterrupt):
                        entry = "/quit"
                    if entry == "/quit" or monotonic() >= deadline:
                        break
                    ticket = question["ticket"]
                    from .assessment import item

                    unit = item(**ticket)["unit"]
                    graded = await ask(
                        "Evaluate my practice response",
                        {
                            "tool": "assessment",
                            "inputs": {
                                "ticket": ticket,
                                "response": entry,
                                **({"unit": unit} if unit else {}),
                            },
                        },
                    )
                    completed += 1
                    if graded.calculations and graded.calculations[0]["inputs"]["verdict"] == "correct":
                        correct += 1
                    print(graded.summary)
                print(f"Practice score {correct}/{len(exam['questions'])}. Responses submitted: {completed}.")
                ticket = None
                continue
            show(r, args.json)
            if r.calculations:
                data = r.calculations[0]["inputs"]
                last_topic = data.get("topic", last_topic)
                ticket = data.get("ticket", ticket)
        return 0
    q = args.query or args.topic or args.tool
    if not q:
        raise ValueError("Use --query, --tool, --interactive or --health.")
    r = await ask(q)
    show(r, args.json)
    return 0 if r.status in ("completed", "partial") else 2


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = parser()
    args = p.parse_args()
    try:
        return asyncio.run(run(args))
    except (ValueError, OSError, KeyError) as exc:
        p.exit(2, f"ATHENA: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
