"""Deterministic response scorers for benchmark items.

Scorers return {"score": 0..1, "correct": bool, "detail": str}. They never call a model, so
scoring is reproducible: the same responses always give the same scores. ``rubric`` is a
keyword/regex proxy for qualitative criteria and is labelled as such in reports; it is not a
substitute for expert grading.
"""

import json
import re
from typing import Any

from jsonschema import Draft202012Validator

from ..schemas import TaskError, strict_json

NUMBER = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?")
ANSWER_LINE = re.compile(r"(?:final answer|answer)\s*[:=]\s*(.+)", re.I)
KINDS = ("exact", "numeric", "choice", "contains_all", "regex", "json_schema", "tool_call", "rubric")


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().casefold()).strip(" .!\"'`")


def _answer_part(text: str) -> str:
    m = list(ANSWER_LINE.finditer(text))
    return m[-1].group(1) if m else text


def _json(text: str) -> Any:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("\n") + 1:] if "\n" in t else t
    start = min([i for i in (t.find("{"), t.find("[")) if i >= 0], default=-1)
    if start > 0:
        t = t[start:]
    return strict_json(t)


def score(item: dict, response: str, tool_calls: list[dict] | None = None) -> dict:
    s = item["scoring"]
    kind = s["kind"]
    text = response or ""
    if s.get("require_answer_line") and kind in {"exact", "numeric", "choice"} and not ANSWER_LINE.search(text):
        # The prompt demanded a final 'Answer:' line. Without it, any number found is a stray (e.g. part of an ID
        # in a response cut off mid-calculation), so it must not be credited.
        return {"score": 0.0, "correct": False, "detail": "no final 'Answer:' line (response cut off or format not followed)"}
    if kind == "exact":
        expected = [normalise(e) for e in ([s["expected"]] if isinstance(s["expected"], str) else s["expected"])]
        got = normalise(_answer_part(text))
        ok = got in expected or bool(s.get("allow_substring") and any(e in normalise(text) for e in expected))
        return {"score": float(ok), "correct": bool(ok), "detail": f"expected one of {expected[:3]}, got '{got[:80]}'"}
    if kind == "numeric":
        nums = NUMBER.findall(_answer_part(text))
        if not nums:
            return {"score": 0.0, "correct": False, "detail": "no number found in the response"}
        value = float(nums[-1].replace(",", ""))
        exp = float(s["expected"])
        tol = float(s.get("abs_tol", 0)) + float(s.get("rel_tol", 1e-9)) * abs(exp)
        ok = abs(value - exp) <= tol
        return {"score": float(ok), "correct": ok, "detail": f"expected {exp} ± {tol:.3g}, got {value}"}
    if kind == "choice":
        # Answer line if present; otherwise the option the reply leads with; otherwise a single distinct option.
        # Several options mentioned with no lead is ambiguous and is not credited.
        lines = list(ANSWER_LINE.finditer(text))
        letters = re.findall(r"\b([A-H])\b", (lines[-1].group(1) if lines else text))
        lead = re.match(r"^\W*\(?(?:([A-H])[).:\s]|([a-h])\))", text.strip() + " ")  # lowercase only as "a)", never the article "a"
        if lines and letters:
            got, how = letters[-1].upper(), "answer line"
        elif lead:
            got, how = (lead.group(1) or lead.group(2)).upper(), "leading option"
        elif len(set(letters)) == 1:
            got, how = letters[0].upper(), "only option mentioned"
        else:
            got, how = None, f"ambiguous: options {sorted(set(letters))} mentioned without a clear choice" if letters else "no option letter"
        ok = got == str(s["expected"]).upper()
        return {"score": float(ok), "correct": ok, "detail": f"expected {s['expected']}, got {got} ({how})"}
    if kind == "contains_all":
        low = text.casefold()
        need = s.get("required", [])
        hits = [k for k in need if k.casefold() in low]
        bad = [k for k in s.get("forbidden", []) if k.casefold() in low]
        frac = len(hits) / len(need) if need else 1.0
        ok = len(hits) == len(need) and not bad
        return {"score": 0.0 if bad else frac, "correct": ok, "detail": f"required {len(hits)}/{len(need)}" + (f"; forbidden present: {bad[:3]}" if bad else "")}
    if kind == "regex":
        ok = bool(re.search(s["pattern"], text, re.I | re.S))
        return {"score": float(ok), "correct": ok, "detail": f"pattern {'matched' if ok else 'not matched'}"}
    if kind == "json_schema":
        try:
            data = _json(text)
        except (ValueError, json.JSONDecodeError):
            return {"score": 0.0, "correct": False, "detail": "response is not valid JSON"}
        errors = list(Draft202012Validator(s["schema"]).iter_errors(data))
        if errors:
            return {"score": 0.0, "correct": False, "detail": f"JSON does not satisfy the schema: {errors[0].message[:120]}"}
        wrong = [k for k, v in (s.get("expected_values") or {}).items() if not isinstance(data, dict) or data.get(k) != v]
        ok = not wrong
        return {"score": 1.0 if ok else 0.5, "correct": ok, "detail": "valid JSON" + (f"; wrong values for {wrong[:3]}" if wrong else "")}
    if kind == "tool_call":
        calls = tool_calls or []
        if not calls:
            return {"score": 0.0, "correct": False, "detail": "no tool call made"}
        call = calls[0].get("function", calls[0])
        name = call.get("name")
        args = call.get("arguments", call.get("args", {}))
        if isinstance(args, str):
            try:
                args = strict_json(args)
            except ValueError:
                args = {}
        name_ok = name == s["tool"]
        missing = [k for k, v in (s.get("arguments") or {}).items() if not isinstance(args, dict) or args.get(k) != v]
        ok = name_ok and not missing and len(calls) <= int(s.get("max_calls", 1))
        return {"score": float(ok) if name_ok else 0.0, "correct": ok, "detail": f"tool {name} ({'expected' if name_ok else 'expected ' + s['tool']})" + (f"; argument mismatch {missing[:3]}" if missing else "")}
    if kind == "rubric":
        total = 0.0
        got = 0.0
        met = []
        for c in s["criteria"]:
            w = float(c.get("weight", 1))
            total += w
            hit = (re.search(c["pattern"], text, re.I | re.S) is not None) if c.get("pattern") else all(k.casefold() in text.casefold() for k in c.get("keywords", []))
            if hit:
                got += w
                met.append(c["id"])
        frac = got / total if total else 0.0
        return {"score": frac, "correct": frac >= float(s.get("pass_threshold", 1.0)), "detail": f"criteria met: {met} (keyword/regex proxy, not expert grading)"}
    raise TaskError("invalid_inputs", f"Unknown scoring kind {kind}.")


ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "pattern": r"^[A-Za-z0-9][\w.:-]{0,63}$"},
        "category": {"type": "string", "minLength": 1, "maxLength": 80},
        "prompt": {"type": "string", "minLength": 1, "maxLength": 20000},
        "system": {"type": "string", "maxLength": 4000},
        "max_tokens": {"type": "integer", "minimum": 1, "maximum": 8000},
        "tools": {"type": "array", "maxItems": 10},
        "scoring": {"type": "object", "properties": {"kind": {"enum": list(KINDS)}}, "required": ["kind"]},
    },
    "required": ["id", "category", "prompt", "scoring"],
    "additionalProperties": False,
}
SUITE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "minLength": 1, "maxLength": 120},
        "version": {"type": "string", "maxLength": 40},
        "description": {"type": "string", "maxLength": 2000},
        "items": {"type": "array", "items": ITEM_SCHEMA, "minItems": 1, "maxItems": 500},
        "settings": {"type": "object"},
    },
    "required": ["name", "items"],
    "additionalProperties": False,
}
