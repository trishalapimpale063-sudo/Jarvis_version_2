"""Pre-upload checks for the three HackerRank Orchestrate files: code ZIP, output file and AI chat transcript.

Preparation tooling written on 9 Dec 2026, before the event (engineering/ORCHESTRATE.md §6). It is NOT part of any
submission. Passing it is not a compliance guarantee: the official rules and the problem statement decide.

  python competition/orchestrate_check.py --zip code.zip --output output.csv --transcript chat.md \
      [--spec challenge_spec.json] [--data provided_data/] [--limit 50000000] [--json report.json]

Exit code: 0 no failures, 1 at least one failure, 2 bad arguments. Secret-looking values are reported by kind and
location only; their values are never printed or written.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

LIMIT = 50_000_000            # per file (help.hackerrank.com, Orchestrate, Step 3)
CODE_TARGET = 40_000_000      # the owner's safety margin for the code ZIP
SCAN_MAX = 2_000_000          # bytes of one text file that are scanned for secrets
FAIL_DIRS = {"venv", ".venv", "virtualenv", "site-packages", "__pycache__", "node_modules", ".git", ".hg", ".svn",
             ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox", "build", "dist", ".ipynb_checkpoints"}
WARN_DIRS = {".idea", ".vscode"}
FAIL_SUFFIXES = {".pyc", ".pyo"}
WARN_SUFFIXES = {".exe", ".dll", ".so", ".dylib", ".whl", ".zip", ".7z", ".tar", ".gz", ".pkl", ".pt", ".bin",
                 ".safetensors", ".gguf", ".onnx", ".db", ".sqlite"}
SAFE_ENV = re.compile(r"\.env\.(?:example|sample|template|dist)$", re.I)
SECRETS = {
    "Anthropic key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "OpenAI-style key": re.compile(r"\bsk-(?!ant-)(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,})"),
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "Slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
    "hard-coded credential": re.compile(
        r"(?i)\b(?:api[_-]?key|secret[_-]?key|client[_-]?secret|access[_-]?token|auth[_-]?token|password)\b"
        r"[\"']?\s*[:=]\s*[\"'](?!(?:your|my|example|sample|dummy|placeholder|changeme|xxx|<|\$\{|os\.environ))"
        r"[^\"'\s]{16,}[\"']"),
}
HOME_PATH = re.compile(r"(?i)\b[A-Z]:[\\/]+Users[\\/]+[^\\/\s\"'<>|]+|/home/[a-z_][a-z0-9_-]*/|/Users/[A-Za-z0-9._-]+/")


class Report:
    def __init__(self):
        self.items = []                                       # (part, level, message)

    def add(self, part, level, message):
        self.items.append((part, level, message))

    def failed(self):
        return any(level == "FAIL" for _, level, _ in self.items)

    def as_dict(self):
        return {"verdict": "FAIL" if self.failed() else "PASS",
                "note": "Local checks only; the official rules and problem statement decide compliance.",
                "items": [{"part": p, "level": lv, "message": m} for p, lv, m in self.items]}


def secrets_in(text: str) -> list:
    """[(kind, line number)], never the value."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for kind, pattern in SECRETS.items():
            if pattern.search(line):
                found.append((kind, number))
                break
    return found


def _text(data: bytes):
    if b"\0" in data[:8000]:
        return None
    return data.decode("utf-8", errors="replace")


def digest(data: bytes) -> str:
    """Content hash; text is compared with LF line endings, so a CRLF/LF re-save of a data file is still recognised."""
    return hashlib.sha256(data if b"\0" in data[:8000] else data.replace(b"\r\n", b"\n")).hexdigest()


def file_hashes(paths) -> dict:
    """content hash -> file name, for every file under the given files or folders."""
    out = {}
    for raw in paths or ():
        root = Path(raw)
        for path in ([root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())):
            out[digest(path.read_bytes())] = path.name
    return out


def check_zip(path: Path, report: Report, limit=LIMIT, target=CODE_TARGET, data=()):
    part = "code ZIP"
    if not path.is_file():
        report.add(part, "FAIL", f"{path} does not exist")
        return
    size = path.stat().st_size
    report.add(part, "FAIL" if size > limit else "WARN" if size > target else "OK",
               f"{size:,} bytes (limit {limit:,}, target {target:,})")
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        report.add(part, "FAIL", "not a readable ZIP file")
        return
    with archive:
        bad = archive.testzip()
        if bad is not None:
            report.add(part, "FAIL", f"CRC error in {bad}")
        provided = file_hashes(data)
        seen, readme, total = {}, None, 0
        for info in archive.infolist():
            name = info.filename
            total += info.file_size
            posix = PurePosixPath(name.replace("\\", "/"))
            if "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in posix.parts:
                report.add(part, "FAIL", f"unsafe path in the archive: {name!r}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                report.add(part, "FAIL", f"symbolic link in the archive: {name}")
            key = name.casefold().rstrip("/")
            if key in seen:
                report.add(part, "FAIL", f"duplicate entry: {name}")
            seen[key] = name
            if info.is_dir():
                continue
            dirs = {p.casefold() for p in posix.parts[:-1]}
            if dirs & FAIL_DIRS or any(p.endswith(".egg-info") for p in dirs):
                report.add(part, "FAIL", f"environment, cache or build output must be excluded: {name}")
                continue
            if dirs & WARN_DIRS:
                report.add(part, "WARN", f"editor settings included: {name}")
            suffix = posix.suffix.casefold()
            if suffix in FAIL_SUFFIXES:
                report.add(part, "FAIL", f"compiled file must be excluded: {name}")
                continue
            if suffix in WARN_SUFFIXES:
                report.add(part, "WARN", f"binary or archive included; is it needed? {name} ({info.file_size:,} B)")
            if posix.name.casefold() == ".env" or (posix.name.casefold().startswith(".env.") and not SAFE_ENV.search(posix.name)):
                report.add(part, "FAIL", f"environment file with possible secrets: {name}")
            if re.fullmatch(r"(?i)readme(?:\.(?:md|txt|rst))?", posix.name) and len(posix.parts) <= 2:
                if readme is None or len(posix.parts) < len(PurePosixPath(readme).parts):
                    readme = name
            data_bytes = archive.read(info) if info.file_size <= SCAN_MAX or provided else b""
            if provided and data_bytes and digest(data_bytes) in provided:
                report.add(part, "FAIL", f"provided data file must be excluded: {name} "
                                         f"(same content as {provided[digest(data_bytes)]})")
            text = _text(data_bytes[:SCAN_MAX]) if data_bytes else None
            if text is None:
                continue
            for kind, line in secrets_in(text):
                report.add(part, "FAIL", f"secret-looking value ({kind}) in {name}:{line}")
            if HOME_PATH.search(text):
                report.add(part, "WARN", f"hard-coded personal folder path in {name}")
        if total > 1_000_000_000:
            report.add(part, "WARN", f"uncompressed size {total:,} bytes is very large")
        if readme is None:
            report.add(part, "FAIL", "no README at the top of the archive (setup and run steps are required)")
        else:
            text = (_text(archive.read(readme)) or "").casefold()
            missing = [what for what, words in (("setup", ("install", "setup", "set up", "requirements")),
                                                ("run", ("run", "usage", "python ", "command")),
                                                ("environment variables", ("environment variable", "env var", ".env",
                                                                           "export ", "$env:", "os.environ")))
                       if not any(w in text for w in words)]
            report.add(part, "WARN" if missing else "OK",
                       f"README {readme}" + (f" does not mention: {', '.join(missing)}" if missing else " found"))


def _records(path: Path, spec: dict):
    fmt = (spec.get("format") or path.suffix.lstrip(".")).casefold()
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        yield "bom"
    text = raw.decode("utf-8-sig")
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=spec.get("delimiter", ","))
        yield ("header", reader.fieldnames or [])
        for row in reader:
            yield ("row", row)
    elif fmt == "jsonl":
        yield ("header", None)
        for number, line in enumerate(text.splitlines(), 1):
            if line.strip():
                yield ("row", json.loads(line))
    elif fmt == "json":
        doc = json.loads(text)
        doc = doc.get(spec["records_key"]) if spec.get("records_key") and isinstance(doc, dict) else doc
        if not isinstance(doc, list):
            raise ValueError("JSON output must be a list of records (set records_key for a wrapped list)")
        yield ("header", None)
        for row in doc:
            yield ("row", row)
    else:
        raise ValueError(f"unknown output format {fmt!r}: set format to csv, json or jsonl in the spec")


def input_ids(spec: dict) -> list | None:
    source = spec.get("input")
    if not source:
        return None
    path, column = Path(source["path"]), source.get("id_column") or spec.get("id_column")
    if path.suffix.casefold() == ".txt":
        return [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    ids = []
    for item in _records(path, {"format": source.get("format") or path.suffix.lstrip(".")}):
        if isinstance(item, tuple) and item[0] == "row":          # skips the byte-order-mark notice
            ids.append(str(item[1].get(column, "")).strip())
    return ids


def check_output(path: Path, report: Report, spec: dict, limit=LIMIT):
    part = "output"
    if not path.is_file():
        report.add(part, "FAIL", f"{path} does not exist")
        return
    size = path.stat().st_size
    report.add(part, "FAIL" if size > limit else "OK", f"{size:,} bytes (limit {limit:,})")
    if not spec:
        report.add(part, "WARN", "no --spec given: only the size was checked")
        return
    id_col, columns = spec.get("id_column"), spec.get("columns") or []
    allowed = {k: set(v) for k, v in (spec.get("allowed") or {}).items()}
    fold = bool(spec.get("case_insensitive"))
    if fold:
        allowed = {k: {x.casefold() for x in v} for k, v in allowed.items()}
    required = spec.get("required_non_empty") or []
    ids, rows, problems = [], 0, {"unsupported": 0, "empty": 0}
    try:
        for item in _records(path, spec):
            if item == "bom":
                report.add(part, "WARN", "file starts with a UTF-8 byte-order mark")
                continue
            kind, row = item
            if kind == "header":
                if row is not None:
                    missing = [c for c in columns if c not in row]
                    extra = [c for c in row if c not in columns]
                    if missing:
                        report.add(part, "FAIL", f"missing columns: {', '.join(missing)}")
                    if extra and spec.get("exact_columns"):
                        report.add(part, "FAIL", f"unexpected columns: {', '.join(extra)}")
                    if columns and not missing and spec.get("exact_columns") and list(row) != columns:
                        report.add(part, "FAIL", "columns are not in the required order")
                continue
            rows += 1
            if not isinstance(row, dict):
                report.add(part, "FAIL", f"record {rows} is not an object")
                continue
            if id_col:
                ids.append(str(row.get(id_col, "") if row.get(id_col) is not None else "").strip())
            for column, values in allowed.items():
                value = str(row.get(column, "") if row.get(column) is not None else "").strip()
                if (value.casefold() if fold else value) not in values:
                    problems["unsupported"] += 1
                    if problems["unsupported"] <= 5:
                        report.add(part, "FAIL", f"record {rows}: {column}={value[:40]!r} is not an allowed value")
            for column in required:
                if not str(row.get(column, "") if row.get(column) is not None else "").strip():
                    problems["empty"] += 1
                    if problems["empty"] <= 5:
                        report.add(part, "FAIL", f"record {rows}: {column} is empty")
    except (ValueError, UnicodeDecodeError, csv.Error) as exc:
        report.add(part, "FAIL", f"cannot be read as {spec.get('format', 'the stated format')}: {str(exc)[:120]}")
        return
    for key, count in problems.items():
        if count > 5:
            report.add(part, "FAIL", f"{count} records in total with {key} values")
    report.add(part, "OK" if rows else "FAIL", f"{rows} record(s)")
    if id_col:
        blank = sum(1 for i in ids if not i)
        dupes = sorted({i for i in ids if i and ids.count(i) > 1})
        if blank:
            report.add(part, "FAIL", f"{blank} record(s) without {id_col}")
        if dupes:
            report.add(part, "FAIL", f"duplicate {id_col}: {', '.join(dupes[:10])}" + (" …" if len(dupes) > 10 else ""))
        expected = input_ids(spec)
        if expected is not None:
            have, want = set(ids), set(expected)
            missing, extra = sorted(want - have), sorted(have - want - {""})
            report.add(part, "FAIL" if missing or extra else "OK",
                       f"input reconciliation: {len(want)} expected, {len(missing)} missing, {len(extra)} unexpected"
                       + (f" (missing: {', '.join(missing[:10])})" if missing else "")
                       + (f" (unexpected: {', '.join(extra[:10])})" if extra else ""))


def check_transcript(path: Path, report: Report, limit=LIMIT):
    part = "transcript"
    if not path.is_file():
        report.add(part, "FAIL", f"{path} does not exist")
        return
    size = path.stat().st_size
    report.add(part, "FAIL" if size > limit else "FAIL" if size == 0 else "OK", f"{size:,} bytes (limit {limit:,})")
    raw = path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None or "\0" in text[:8000]:
        report.add(part, "WARN", "not plain text; secrets were not scanned")
        return
    found = secrets_in(text)
    for kind, line in found[:20]:
        report.add(part, "FAIL", f"secret-looking value ({kind}) at line {line}: remove it the way the rules allow")
    if len(found) > 20:
        report.add(part, "FAIL", f"{len(found)} secret-looking values in total")
    if HOME_PATH.search(text):
        report.add(part, "WARN", "contains personal folder paths (may reveal your user name)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pre-upload checks for HackerRank Orchestrate files.")
    ap.add_argument("--zip", type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--transcript", type=Path)
    ap.add_argument("--spec", type=Path, help="JSON: format, id_column, columns, allowed, required_non_empty, input")
    ap.add_argument("--data", type=Path, action="append", help="provided data file or folder that must not be zipped")
    ap.add_argument("--limit", type=int, default=LIMIT)
    ap.add_argument("--json", type=Path, help="write the report here")
    args = ap.parse_args(argv)
    if not (args.zip or args.output or args.transcript):
        ap.print_usage(sys.stderr)
        return 2
    spec = json.loads(args.spec.read_text(encoding="utf-8-sig")) if args.spec else {}
    report = Report()
    if args.zip:
        check_zip(args.zip, report, limit=args.limit, data=args.data)
    if args.output:
        check_output(args.output, report, spec, limit=args.limit)
    if args.transcript:
        check_transcript(args.transcript, report, limit=args.limit)
    for part, level, message in report.items:
        print(f"[{level}] {part}: {message}")
    result = report.as_dict()
    print(f"\n{result['verdict']}. {result['note']}")
    if args.json:
        args.json.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 1 if report.failed() else 0


if __name__ == "__main__":
    raise SystemExit(main())
