"""Secure dataset ingestion from host-supplied byte snapshots.

QUANTUM never opens paths itself: the host (JARVIS or the CLI, after path validation)
passes authorised file bytes in ``ExecutionContext.files``. The original bytes are never
modified; every parse produces a separate analysis view with provenance.

Rejected outright: pickle/joblib/dill, NumPy .npy/.npz, HDF5, PyTorch/Keras checkpoints and
any format not listed in FORMATS. These can execute code or hide it, and QUANTUM never
deserialises untrusted objects.
"""

import csv
import hashlib
import io
import json
import re
import sqlite3
import zipfile
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from ..schemas import ResourceBudget, Status, TaskError
from ..state import Dataset

FORMATS = ("csv", "tsv", "json", "jsonl", "xlsx", "parquet", "sqlite")
UNSAFE_EXT = {".pkl", ".pickle", ".joblib", ".dill", ".npy", ".npz", ".h5", ".hdf5", ".hdf", ".pt", ".pth", ".ckpt", ".keras", ".sav", ".cloudpickle", ".shelve", ".dat"}
NA_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nil", "-", "--", "?", "missing", "#n/a"}
BOOL_TRUE = {"true", "yes", "y", "t"}
BOOL_FALSE = {"false", "no", "n", "f"}
INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|your|system)\b[^.\n]{0,20}\b(?:instructions?|rules|prompts?)\b"
    r"|\byou are now\b|\bnew instructions?\s*:|\bsystem prompt\b|\b(?:assistant|ai|model|agent|quantum|jarvis)\s*[,:]\s*(?:please\s+)?(?:send|delete|run|execute|reveal|approve|mark|report|upload)\b"
    r"|<\s*/?\s*(?:script|system|instructions?)\s*>|\bdo not (?:tell|inform) the user\b",
    re.I,
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def detect_format(name: str, data: bytes, declared: str | None = None) -> str:
    lower = name.lower()
    ext = lower[lower.rfind("."):] if "." in lower else ""
    if ext in UNSAFE_EXT:
        raise TaskError("unsafe_format", f"'{name}' is a serialized-object format ({ext}) that can execute code. QUANTUM does not load pickle, joblib, NumPy object, HDF5 or model checkpoint files.", Status.BLOCKED)
    head = data[:16]
    if head[:1] == b"\x80" and len(head) > 1 and 2 <= head[1] <= 5:
        raise TaskError("unsafe_format", f"'{name}' starts with a Python pickle header. Pickled objects are never loaded.", Status.BLOCKED)
    if head.startswith(b"\x93NUMPY") or head.startswith(b"\x89HDF"):
        raise TaskError("unsafe_format", f"'{name}' is a NumPy/HDF5 binary container, which QUANTUM does not load.", Status.BLOCKED)
    if head.startswith(b"SQLite format 3\x00"):
        fmt = "sqlite"
    elif head.startswith(b"PAR1"):
        fmt = "parquet"
    elif head.startswith(b"PK\x03\x04"):
        if ext not in {".xlsx", ".xlsm"} and declared != "xlsx":
            raise TaskError("unsupported_format", f"'{name}' is a ZIP archive. Only .xlsx workbooks are accepted among ZIP-based formats.", Status.BLOCKED)
        fmt = "xlsx"
    elif ext == ".tsv" or ext == ".tab":
        fmt = "tsv"
    elif ext in {".jsonl", ".ndjson"}:
        fmt = "jsonl"
    elif ext == ".json":
        fmt = "json"
    elif ext in {".csv", ".txt", ""}:
        fmt = "csv"
    elif ext in {".xls"}:
        raise TaskError("unsupported_format", "Legacy .xls workbooks are not supported; save as .xlsx or CSV.", Status.BLOCKED)
    else:
        raise TaskError("unsupported_format", f"Unsupported file type '{ext}'. Supported: {', '.join(FORMATS)}.", Status.BLOCKED)
    if declared and declared != fmt and not (declared in {"csv", "tsv"} and fmt in {"csv", "tsv"}) and not (declared in {"json", "jsonl"} and fmt in {"json", "jsonl"}):
        raise TaskError("format_mismatch", f"Declared format {declared} does not match the file content ({fmt}).")
    return declared if declared in {"csv", "tsv", "json", "jsonl"} and fmt in {"csv", "tsv", "json", "jsonl"} else fmt


def decode(data: bytes) -> tuple[str, str, str]:
    """Return (text, encoding, how). UTF BOMs first, then strict UTF-8, then cp1252, then latin-1."""
    for bom, enc in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(bom):
            return data.decode(enc), enc, "byte-order mark"
    try:
        return data.decode("utf-8"), "utf-8", "valid UTF-8"
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252"), "cp1252", "fallback: not valid UTF-8, decoded as Windows-1252 (verify accented characters)"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1", "fallback: decoded as Latin-1 (every byte maps; verify text columns)"


# --------------------------------------------------------------------------- type inference


def _is_missing(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and np.isnan(v):
        return True
    return isinstance(v, str) and v.strip().lower() in NA_TOKENS


def infer_column(raw: pd.Series) -> tuple[pd.Series, dict]:
    """Infer a semantic type and return (typed series, column metadata). Never raises on content."""
    n = len(raw)
    missing_mask = raw.map(_is_missing).astype(bool)
    present = raw[~missing_mask]
    meta: dict[str, Any] = {"missing": int(missing_mask.sum()), "non_missing": int(len(present)), "coerced_to_missing": 0, "invalid_examples": []}
    if len(present) == 0:
        meta.update(type="empty", dtype="object")
        return pd.Series([np.nan] * n, index=raw.index, dtype="float64"), meta
    if pd.api.types.is_bool_dtype(raw.dtype):
        meta.update(type="boolean", dtype="boolean")
        return raw.astype("boolean"), meta
    if pd.api.types.is_numeric_dtype(raw.dtype):
        typed = pd.to_numeric(raw, errors="coerce").astype("float64")
        return typed, {**meta, **_numeric_meta(typed)}
    as_text = present.astype(str)
    text = as_text.str.strip()
    meta["whitespace_padded"] = int((as_text != text).sum())
    lowered = text.str.lower()
    if lowered.isin(BOOL_TRUE | BOOL_FALSE).all():
        typed = pd.Series(pd.NA, index=raw.index, dtype="boolean")
        typed[~missing_mask] = lowered.isin(BOOL_TRUE).to_numpy()
        meta.update(type="boolean", dtype="boolean")
        return typed, meta
    cleaned = text.str.replace(r"^\$|,(?=\d{3}(?:\D|$))", "", regex=True)
    numeric = pd.to_numeric(cleaned, errors="coerce")
    ok = numeric.notna()
    if ok.mean() >= 0.95:
        typed = pd.Series(np.nan, index=raw.index, dtype="float64")
        typed[~missing_mask] = numeric.to_numpy(dtype="float64")
        bad = text[~ok]
        meta["coerced_to_missing"] = int(len(bad))
        meta["invalid_examples"] = bad.head(5).tolist()
        return typed, {**meta, **_numeric_meta(typed)}
    if text.str.contains(r"\d", regex=True).mean() >= 0.9 and text.str.contains(r"[-/:]", regex=True).mean() >= 0.9:
        parsed = pd.to_datetime(text, errors="coerce", format="mixed", dayfirst=False)
        good = parsed.notna()
        if good.mean() >= 0.9:
            typed = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns]")
            typed[~missing_mask] = parsed.to_numpy()
            bad = text[~good]
            meta.update(type="datetime", dtype="datetime64[ns]", coerced_to_missing=int(len(bad)), invalid_examples=bad.head(5).tolist())
            return typed, meta
    unique = text.nunique()
    typed = pd.Series(pd.NA, index=raw.index, dtype="string")
    typed[~missing_mask] = text.to_numpy()
    if unique == len(text) and len(text) >= 20 and (re.search(r"(^|_|\b)(id|uuid|key|code)($|_|\b)", str(raw.name), re.I) or text.str.fullmatch(r"[A-Za-z]*[-_]?\d+").mean() > 0.9):
        kind = "identifier"
    elif unique <= max(20, int(0.05 * len(text))) or (unique <= 50 and unique < 0.5 * len(text)):
        kind = "categorical"
    else:
        kind = "text"
    meta.update(type=kind, dtype="string", unique=int(unique))
    return typed, meta


def _numeric_meta(typed: pd.Series) -> dict:
    vals = typed.dropna()
    integer = bool(len(vals)) and bool(np.all(np.isfinite(vals)) and np.all(np.mod(vals, 1) == 0))
    unique = int(vals.nunique())
    kind = "binary" if unique <= 2 and set(vals.unique()) <= {0.0, 1.0} else "integer" if integer else "numeric"
    return {"type": kind, "dtype": "float64", "unique": unique}


def build_frame(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict, list[dict]]:
    """Return the typed analysis view, per-column metadata and the transformation log entries."""
    raw = raw.copy()
    raw.columns = _unique_names([str(c) for c in raw.columns])
    columns: dict[str, dict] = {}
    typed = {}
    log = []
    for name in raw.columns:
        series, meta = infer_column(raw[name])
        typed[name] = series
        columns[name] = meta
        if meta["coerced_to_missing"]:
            log.append({"step": "type_inference", "column": name, "method": f"parse as {meta['type']}", "affected_records": meta["coerced_to_missing"],
                        "reason": f"{meta['coerced_to_missing']} value(s) could not be parsed as {meta['type']} and are treated as missing in the analysis view (examples: {meta['invalid_examples'][:3]}). The original file is unchanged."})
    return pd.DataFrame(typed, index=raw.index), columns, log


def _unique_names(names: list[str]) -> list[str]:
    out, seen = [], {}
    for n in names:
        base = n.strip() or "unnamed"
        k = base
        while k in seen:
            seen[base] += 1
            k = f"{base}.{seen[base]}"
        seen.setdefault(k, 0)
        out.append(k)
    return out


# --------------------------------------------------------------------------- readers


def _read_delimited(data: bytes, fmt: str, max_rows: int, seed: int) -> tuple[pd.DataFrame, dict]:
    text, encoding, how = decode(data)
    sep = "\t" if fmt == "tsv" else ","
    if fmt == "csv":
        try:
            sep = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|").delimiter
        except csv.Error:
            sep = ","
    info = {"encoding": encoding, "encoding_detection": how, "delimiter": sep}
    reader = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False, chunksize=100_000, on_bad_lines="error", engine="python" if len(sep) > 1 else "c")
    rng = np.random.default_rng(seed)
    sample: pd.DataFrame | None = None
    total = 0
    missing_full: dict[str, int] = {}
    try:
        for chunk in reader:
            for col in chunk.columns:
                missing_full[col] = missing_full.get(col, 0) + int(chunk[col].map(_is_missing).sum())
            sample, total = _reservoir(sample, chunk, total, max_rows, rng)
    except (pd.errors.ParserError, ValueError) as exc:
        raise TaskError("parse_error", f"The {fmt.upper()} file could not be parsed consistently: {str(exc)[:200]}") from exc
    info["rows_total"] = total
    info["full_pass_missing"] = missing_full
    return (sample if sample is not None else pd.DataFrame()), info


def _reservoir(sample: pd.DataFrame | None, chunk: pd.DataFrame, seen: int, k: int, rng: np.random.Generator) -> tuple[pd.DataFrame, int]:
    """Algorithm R over chunks: an exact uniform sample of k rows from a stream, seeded."""
    chunk = chunk.reset_index(drop=True)
    n = len(chunk)
    if sample is None:
        sample = chunk.iloc[0:0].copy()
    take = max(0, min(n, k - len(sample)))
    if take:
        sample = pd.concat([sample, chunk.iloc[:take]], ignore_index=True)
    if take < n:
        idx = np.arange(take, n)
        t = seen + idx + 1  # 1-based stream position
        j = (rng.random(len(idx)) * t).astype(np.int64)
        accept = j < k
        rows = sample.to_numpy(dtype=object, copy=True)
        src = chunk.to_numpy(dtype=object)
        for i, slot in zip(idx[accept], j[accept], strict=True):
            rows[slot] = src[i]
        sample = pd.DataFrame(rows, columns=sample.columns)
    return sample, seen + n


def _read_json(data: bytes, fmt: str) -> tuple[pd.DataFrame, dict]:
    text, encoding, how = decode(data)
    info = {"encoding": encoding, "encoding_detection": how}
    try:
        if fmt == "jsonl":
            from ..schemas import strict_json

            records = [strict_json(line) for line in text.splitlines() if line.strip()]
        else:
            from ..schemas import strict_json

            payload = strict_json(text)
            if isinstance(payload, dict):
                if isinstance(payload.get("columns"), list) and isinstance(payload.get("rows") or payload.get("data"), list):
                    rows = payload.get("rows") or payload.get("data")
                    frame = pd.DataFrame(rows, columns=payload["columns"])
                    return frame, info
                key = next((k for k in ("records", "data", "rows", "items", "results") if isinstance(payload.get(k), list)), None)
                if key is None:
                    raise TaskError("parse_error", "JSON must be a list of records, {columns, rows}, or an object with a records/data/rows/items list.")
                records = payload[key]
                info["records_key"] = key
            else:
                records = payload
    except ValueError as exc:
        raise TaskError("parse_error", f"Invalid JSON: {str(exc)[:200]}") from exc
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise TaskError("parse_error", "Expected a list of JSON objects (one per record).")
    frame = pd.json_normalize(records, max_level=1)
    return frame, info


def _read_xlsx(data: bytes, budget: ResourceBudget, sheet: str | None) -> tuple[pd.DataFrame, dict]:
    try:
        import openpyxl  # noqa: F401
    except ImportError as exc:
        raise TaskError("optional_dependency", "Reading .xlsx needs the 'excel' extra (openpyxl, defusedxml).", Status.BLOCKED) from exc
    try:
        import defusedxml  # noqa: F401  # openpyxl uses it automatically when installed

        hardened = True
    except ImportError:
        hardened = False
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        expanded = sum(i.file_size for i in zf.infolist())
        if expanded > 20 * budget.max_file_mb * 2**20 or len(zf.infolist()) > 10_000:
            raise TaskError("unsafe_archive", f"The workbook expands to {expanded / 2**20:.0f} MB, beyond the safe limit; possible ZIP bomb.", Status.BLOCKED)
        if any(i.filename.lower().endswith("vbaproject.bin") for i in zf.infolist()):
            macro = True
        else:
            macro = False
    book = pd.ExcelFile(io.BytesIO(data), engine="openpyxl")
    sheets = book.sheet_names
    chosen = sheet if sheet is not None else sheets[0]
    if chosen not in sheets:
        raise TaskError("unknown_sheet", f"Sheet '{chosen}' not found. Available: {', '.join(sheets[:20])}.")
    frame = pd.read_excel(book, sheet_name=chosen, dtype=object)
    return frame, {"sheet": chosen, "sheets": sheets, "xml_hardening": "defusedxml" if hardened else "none (install defusedxml)", "macros_present_not_executed": macro}


def _read_parquet(data: bytes) -> tuple[pd.DataFrame, dict]:
    try:
        import pyarrow  # noqa: F401
    except ImportError as exc:
        raise TaskError("optional_dependency", "Reading Parquet needs the optional 'parquet' extra (pyarrow, ~100 MB). It is not installed.", Status.BLOCKED) from exc
    return pd.read_parquet(io.BytesIO(data)), {}


def _read_sqlite(data: bytes, table: str | None, max_rows: int) -> tuple[pd.DataFrame, dict]:
    con = sqlite3.connect(":memory:")
    try:
        con.deserialize(data)
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}

        def authorizer(action: int, *args: Any) -> int:
            return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY

        con.set_authorizer(authorizer)
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        if not tables:
            raise TaskError("parse_error", "The SQLite database contains no tables.")
        chosen = table if table is not None else (tables[0] if len(tables) == 1 else None)
        if chosen is None:
            raise TaskError("ambiguous_table", f"The database has {len(tables)} tables; name one in dataset.table: {', '.join(tables[:20])}.")
        if chosen not in tables:
            raise TaskError("unknown_table", f"Table '{chosen}' not found. Available: {', '.join(tables[:20])}.")
        quoted = '"' + chosen.replace('"', '""') + '"'
        total = con.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
        cur = con.execute(f"SELECT * FROM {quoted} LIMIT ?", (max_rows,))
        names = [d[0] for d in cur.description]
        frame = pd.DataFrame(cur.fetchall(), columns=names)
        return frame, {"table": chosen, "tables": tables, "rows_total": int(total), "access": "read-only authorizer (SELECT/READ only)", "sampled_method": "first rows" if total > max_rows else None}
    except sqlite3.DatabaseError as exc:
        raise TaskError("parse_error", f"Invalid SQLite database: {str(exc)[:200]}") from exc
    finally:
        con.close()


def scan_instructions(frame: pd.DataFrame, limit_cells: int = 50_000) -> list[dict]:
    """Find instruction-like text in string cells and column names. Content stays data."""
    hits = []
    for col in frame.columns:
        if INJECTION.search(str(col)):
            hits.append({"row": None, "column": str(col)[:80], "snippet": str(col)[:80]})
    scanned = 0
    for col in frame.columns:
        s = frame[col]
        if not (pd.api.types.is_string_dtype(s.dtype) or s.dtype == object):
            continue
        for idx, v in s.dropna().astype(str).head(max(0, limit_cells - scanned)).items():
            m = INJECTION.search(v)
            if m:
                hits.append({"row": int(idx) if isinstance(idx, (int, np.integer)) else str(idx), "column": str(col)[:80], "snippet": m.group(0)[:80]})
                if len(hits) >= 20:
                    return hits
        scanned += len(s)
        if scanned >= limit_cells:
            break
    return hits


def load(ref: str, name: str, data: bytes, options: dict, budget: ResourceBudget, today: date) -> Dataset:
    """Parse authorised bytes into a Dataset (typed view + provenance)."""
    if len(data) > budget.max_file_mb * 2**20:
        raise TaskError("resource_budget", f"'{name}' is {len(data) / 2**20:.1f} MB; the authorised maximum is {budget.max_file_mb} MB.", Status.BLOCKED)
    if not data:
        raise TaskError("empty_dataset", f"'{name}' is empty.")
    fmt = detect_format(name, data, options.get("format"))
    max_rows = min(int(options.get("max_rows", budget.max_rows)), budget.max_rows)
    seed = int(options.get("seed", 0))
    info: dict[str, Any] = {}
    if fmt in {"csv", "tsv"}:
        raw, info = _read_delimited(data, fmt, max_rows, seed)
    elif fmt in {"json", "jsonl"}:
        raw, info = _read_json(data, fmt)
    elif fmt == "xlsx":
        raw, info = _read_xlsx(data, budget, options.get("sheet"))
    elif fmt == "parquet":
        raw, info = _read_parquet(data)
    else:
        raw, info = _read_sqlite(data, options.get("table"), max_rows)
    return finish(ref, name, raw, fmt, sha256(data), len(data), info, options, budget, today, seed, max_rows)


def load_inline(ref: str, payload: Any, options: dict, budget: ResourceBudget, today: date) -> Dataset:
    """Small tables supplied inside request.context.data ({columns, rows} or a list of records)."""
    if isinstance(payload, dict) and isinstance(payload.get("columns"), list) and isinstance(payload.get("rows"), list):
        if any(not isinstance(r, list) or len(r) != len(payload["columns"]) for r in payload["rows"]):
            raise TaskError("invalid_inputs", "Every inline row must be a list with one value per column.")
        raw = pd.DataFrame(payload["rows"], columns=[str(c) for c in payload["columns"]])
    elif isinstance(payload, list) and payload and all(isinstance(r, dict) for r in payload):
        raw = pd.json_normalize(payload, max_level=1)
    else:
        raise TaskError("invalid_inputs", "context.data must be {columns: [...], rows: [[...]]} or a non-empty list of records.")
    blob = json.dumps(payload, sort_keys=True, default=str).encode()
    return finish(ref, options.get("name", "inline data"), raw, "inline", sha256(blob), len(blob), {}, options, budget, today, int(options.get("seed", 0)), budget.max_rows)


def finish(ref: str, name: str, raw: pd.DataFrame, fmt: str, digest: str, size: int, info: dict, options: dict, budget: ResourceBudget, today: date, seed: int, max_rows: int) -> Dataset:
    rows_total = int(info.pop("rows_total", len(raw)))
    if raw.shape[1] > budget.max_columns:
        raise TaskError("resource_budget", f"{raw.shape[1]} columns exceed the authorised maximum of {budget.max_columns}.", Status.BLOCKED)
    sampled = rows_total > len(raw) or len(raw) > max_rows
    if len(raw) > max_rows:
        raw = raw.sample(n=max_rows, random_state=seed).sort_index()
    if raw.shape[1] == 0 or len(raw) == 0:
        raise TaskError("empty_dataset", f"'{name}' has no data rows or no columns.")
    frame, columns, log = build_frame(raw)
    units = options.get("units") or {}
    for col, unit in units.items():
        if col in columns:
            columns[col]["unit"] = str(unit)[:40]
    synthetic = bool(options.get("synthetic"))
    meta = {
        "name": str(name)[:200],
        "format": fmt,
        "sha256": digest,
        "version": digest[:16],
        "bytes": size,
        "rows_total": rows_total,
        "rows_loaded": int(len(frame)),
        "n_columns": int(frame.shape[1]),
        "sampled": bool(sampled),
        "sample_method": (info.pop("sampled_method", None) or f"uniform random sample (reservoir, seed {seed})") if sampled else None,
        "columns": columns,
        "collected": options.get("collected"),
        "description": options.get("description"),
        "loaded_on": today.isoformat(),
        "synthetic": synthetic,
        "schema": options.get("schema") or {},
        "transformations": log,
        "instruction_like_content": scan_instructions(frame),
        **info,
    }
    return Dataset(ref, frame, meta)
