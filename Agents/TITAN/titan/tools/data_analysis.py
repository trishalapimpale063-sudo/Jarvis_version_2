"""Bounded CSV analysis over host-supplied byte snapshots (standard library only).

Cells are never evaluated. Spreadsheet-formula-shaped cells are reported, not executed.
Statistical modelling belongs to QUANTUM.
"""

import csv
import hashlib
import io
from decimal import Decimal, InvalidOperation
from typing import Any

from ..schemas import TaskError
from .common import CALCULATED, base, check, display, finding, record, step
from .contracts import STR, Tool, arr, variant

MAX_BYTES = 2_000_000
MAX_ROWS = 50_000
FILE_ID = {"type": "string", "pattern": r"^[A-Za-z0-9][\w.-]{0,63}$"}


def parse(value: str) -> Decimal | None:
    text = value.strip().replace(",", "")
    if not text:
        return None
    try:
        n = Decimal(text)
    except InvalidOperation:
        return None
    return n if n.is_finite() else None


def load(ctx: Any, file_id: str) -> tuple[list[dict[str, str]], list[str], str]:
    data = (ctx.files or {}).get(file_id)
    if data is None:
        raise TaskError("missing_file", f"No host-approved file snapshot named {file_id}.")
    if len(data) > MAX_BYTES:
        raise TaskError("file_size", "The file exceeds the 2 MB analysis limit.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TaskError("encoding", "Supply the CSV as UTF-8 text.") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise TaskError("header", "The CSV needs a header row with unique column names.")
    rows = []
    for i, row in enumerate(reader):
        if i >= MAX_ROWS:
            raise TaskError("row_limit", f"The file has more than {MAX_ROWS} rows.")
        if None in row:
            raise TaskError("ragged_row", f"Row {i + 2} has more cells than the header.")
        rows.append({k: v or "" for k, v in row.items()})
    return rows, list(reader.fieldnames), hashlib.sha256(data).hexdigest()


def run(a: dict, ctx: Any, prior: Any) -> dict:
    rows, columns, digest = load(ctx, a["file_id"])
    sid = "file-" + a["file_id"]
    out = base(
        {
            "id": sid,
            "name": f"Host-supplied file {a['file_id']} (sha256 {digest[:16]}…)",
            "date": None,
            "url": None,
            "kind": "file_snapshot",
            "limitation": "Contents were supplied by the host and have not been audited. Results describe the file, not the market.",
        }
    )
    refs = [sid]
    wanted = a.get("columns") or columns
    unknown = [c for c in wanted + [a.get("group_by", ""), a.get("value_column", "")] if c and c not in columns]
    if unknown:
        raise TaskError("unknown_column", f"Unknown column(s): {', '.join(unknown)}.")
    formula_cells = sum(1 for r in rows for v in r.values() if v[:1] in "=+@" and len(v) > 1)
    if formula_cells:
        out["verification"].append(check("formula_cells", "qualified", f"{formula_cells} cell(s) look like spreadsheet formulas. They were treated as text and never evaluated."))
    out["findings"].append(finding(f"File {a['file_id']} has {len(rows)} data rows and {len(columns)} columns.", CALCULATED, refs))
    if a["operation"] == "summary":
        for col in wanted:
            values = [parse(r[col]) for r in rows]
            nums = [v for v in values if v is not None]
            blanks = sum(1 for r in rows if not r[col].strip())
            if nums and len(nums) * 2 >= len(rows) - blanks:  # mostly numeric: summarise and report stray cells
                info = {"file_id": a["file_id"], "column": col, "rows": len(nums)}
                record(out, info, f"{col} / sum", sum(nums, Decimal(0)), "column units", "sum of numeric cells", "user_supplied", refs)
                record(out, info, f"{col} / mean", sum(nums, Decimal(0)) / len(nums), "column units", "sum / count", "user_supplied", refs)
                record(out, info, f"{col} / min", min(nums), "column units", "minimum", "user_supplied", refs)
                record(out, info, f"{col} / max", max(nums), "column units", "maximum", "user_supplied", refs)
                if len(nums) < len(rows) - blanks:
                    out["verification"].append(check("mixed_column", "qualified", f"{col} has {len(rows) - blanks - len(nums)} non-numeric cell(s) that were ignored."))
            else:
                distinct: dict[str, int] = {}
                for r in rows:
                    distinct[r[col]] = distinct.get(r[col], 0) + 1
                top = sorted(distinct.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
                out["findings"].append(finding(f"{col}: {len(distinct)} distinct values; most common: " + ", ".join(f"{k or '(blank)'} ({n})" for k, n in top) + ".", CALCULATED, refs))
            if blanks:
                out["verification"].append(check("blank_cells", "qualified", f"{col} has {blanks} blank cell(s)."))
    else:
        groups: dict[str, Decimal] = {}
        skipped = 0
        for r in rows:
            v = parse(r[a["value_column"]])
            if v is None:
                skipped += 1
                continue
            groups[r[a["group_by"]]] = groups.get(r[a["group_by"]], Decimal(0)) + v
        for key, total in sorted(groups.items(), key=lambda kv: (-kv[1], kv[0]))[:25]:
            record(out, {"file_id": a["file_id"], "group": key, "column": a["value_column"]}, f"{a['group_by']}={key} / {a['value_column']} sum", total, "column units", "sum of value_column within group", "user_supplied", refs)
        if skipped:
            out["verification"].append(check("non_numeric", "qualified", f"Skipped {skipped} row(s) without a numeric {a['value_column']}."))
        if len(groups) > 25:
            out["limitations"].append(f"Showing the 25 largest of {len(groups)} groups.")
        out["findings"].append(finding(f"Largest group by {a['value_column']}: {max(groups, key=lambda k: groups[k]) if groups else 'none'} ({display(max(groups.values())) if groups else '0'}).", CALCULATED, refs))
    out["limitations"].append("Units are taken from the file as-is; TITAN does not convert currencies or reconcile definitions.")
    if len(rows) > 1000:
        out["next_steps"].append(step("delegation_suggestion", f"Run statistical analysis on file {a['file_id']} beyond descriptive totals.", "quantum"))
    return out


TOOL = Tool(
    "csv_analyzer",
    "Descriptive totals and grouped sums for a host-approved CSV snapshot. Never evaluates cell contents.",
    {
        "oneOf": [
            variant("summary", {"file_id": FILE_ID}, {"columns": arr(STR, 30)}),
            variant("group_sum", {"file_id": FILE_ID, "group_by": STR, "value_column": STR}),
        ]
    },
    run,
    permission="file_read",
    category="data",
)
