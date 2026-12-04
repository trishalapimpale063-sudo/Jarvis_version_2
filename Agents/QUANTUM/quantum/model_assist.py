"""Optional, bounded model assistance. Deterministic tools never depend on it.

Three uses, each one schema-bound call (plus at most one repair) inside the task budget:
  classify_mode    when deterministic routing finds no mode;
  parse_objective  maps a free-text request onto column names (only column NAMES and TYPES
                   are sent, instruction-like names are masked, no cell values ever);
  research         explains a concept using QUANTUM's reference notes; numbers in the
                   explanation that do not appear in the notes or the question are flagged.
Model output is published as an unverified hypothesis and never enters a calculation.
"""

import json
import re
from functools import lru_cache
from importlib.resources import files
from typing import Any

from .contracts import NOTE, STR, arr, enum, obj
from .gateway import choose_model, structured_call
from .safety import INJECTION, scrub
from .workflow import MODES

MODEL_SOURCE = {"id": "model-analysis", "name": "Language-model output via the injected gateway", "date": None, "url": None, "kind": "model_hypothesis",
                "limitation": "Unverified model output. QUANTUM used it only to route or interpret the request; no figure from it entered a calculation."}
NUMBER = re.compile(r"\d+(?:\.\d+)?")


@lru_cache(maxsize=1)
def system_prompt() -> str:
    return files("quantum").joinpath("prompts/system.md").read_text(encoding="utf8")


def _messages(payload: dict) -> list[dict]:
    return [{"role": "system", "content": system_prompt()}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]


async def classify_mode(req: Any, ctx: Any, gateway: Any, usage: dict) -> str | None:
    schema = obj({"mode": enum(*MODES, "none")})
    out = await structured_call(gateway, _messages({"task": "classify_mode", "request": scrub(f"{req.objective}\n{req.query}")[:4000], "modes_available": list(MODES)}), schema, "classify_mode", req, ctx, usage, repairs=1)
    return None if out["mode"] == "none" else out["mode"]


async def parse_objective(req: Any, ctx: Any, gateway: Any, usage: dict, columns: dict[str, str]) -> dict:
    masked = {}
    for i, (name, kind) in enumerate(columns.items()):
        masked[name if not INJECTION.search(name) else f"column_{i}"] = kind
    names = list(masked)
    nullable = {"type": ["string", "null"], "maxLength": 200}
    schema = obj({"target": nullable, "features": arr({"type": "string", "maxLength": 200}, 200, 0), "group_column": nullable, "time_column": nullable,
                  "intent": enum("explore", "statistics", "train", "forecast", "anomaly", "cluster", "quality", "visualize")})
    out = await structured_call(gateway, _messages({"task": "parse_objective", "request": scrub(f"{req.objective}\n{req.query}")[:4000], "columns": masked}), schema, "parse_objective", req, ctx, usage, repairs=1)
    real = {n: c for n, c in zip(names, columns, strict=True)}
    clean = {"intent": out["intent"], "features": [real[f] for f in out["features"] if f in real]}
    for k in ("target", "group_column", "time_column"):
        clean[k] = real.get(out[k]) if out.get(k) else None  # anything not an actual column is dropped
    return clean


async def research(req: Any, ctx: Any, gateway: Any, usage: dict, notes: list[dict]) -> dict:
    schema = obj({"explanation": {"type": "string", "minLength": 1, "maxLength": 6000}, "note_ids": arr(STR, 8, 0), "open_questions": arr(NOTE, 6, 0)})
    model, _ = choose_model("deep" in req.constraints, ctx)
    payload = {"task": "research", "question": scrub(req.query)[:4000], "note_ids": [n["id"] for n in notes], "notes": [{"id": n["id"], "title": n["title"], "text": n["text"]} for n in notes]}
    out = await structured_call(gateway, _messages(payload), schema, "research", req, ctx, usage, model=model, repairs=1)
    allowed = set(NUMBER.findall(req.query + " " + " ".join(n["text"] for n in notes)))
    ungrounded = sorted(set(NUMBER.findall(out["explanation"])) - allowed)
    out["note_ids"] = [i for i in out["note_ids"] if i in {n["id"] for n in notes}]
    out["ungrounded_numbers"] = ungrounded[:10]
    return out
