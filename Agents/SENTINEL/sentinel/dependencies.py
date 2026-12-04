"""Static inventories and bounded advisory matching. No package resolution or installation."""

import json
import re
import tomllib
from email.parser import Parser
from functools import lru_cache
from importlib.resources import files
from pathlib import PurePosixPath

from .findings import TOKEN
from .gateway import HttpTransport
from .schemas import strict_json

PACKAGE = re.compile(r"(?:@[a-z0-9._-]+/)?[a-zA-Z0-9][a-zA-Z0-9._/-]{0,119}\Z")
VERSION = re.compile(r"[0-9A-Za-z*<>=~^!.,+_| -]{1,80}\Z")
EXACT = re.compile(r"\d{1,8}(?:\.\d{1,8}){0,6}\Z")
REQ = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^]]+\])?\s*([^;#]*)")
NAMES = {
    "pyproject.toml",
    "poetry.lock",
    "uv.lock",
    "pipfile.lock",
    "metadata",
    "package.json",
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "build.gradle",
    "build.gradle.kts",
}


def recognized(name):
    base = PurePosixPath(name).name.lower()
    return base in NAMES or base.startswith("requirements") and base.endswith(".txt")


@lru_cache(maxsize=1)
def catalog():
    return json.loads(files("sentinel").joinpath("advisories.json").read_text("utf-8"))


def numeric(value):
    if EXACT.fullmatch(value):
        return tuple(map(int, value.split("."))) + (0,) * (7 - len(value.split(".")))
    return None


def disjoint_release_range(spec, introduced, fixed):
    """Prove non-overlap for simple numeric comparisons; leave other syntax unresolved."""
    lower, lower_closed = numeric(introduced), True
    upper, upper_closed = numeric(fixed), False
    for clause in spec.split(","):
        term = re.fullmatch(r"\s*(>=|<=|>|<)\s*([0-9.]+)\s*", clause)
        if not term or (version := numeric(term[2])) is None:
            continue
        op = term[1]
        if op.startswith(">") and version >= lower:
            lower_closed = op == ">=" and (version != lower or lower_closed)
            lower = version
        elif op.startswith("<") and version <= upper:
            upper_closed = op == "<=" and (version != upper or upper_closed)
            upper = version
    return lower > upper or lower == upper and not (lower_closed and upper_closed)


def inventory(name, text):
    base = PurePosixPath(name).name.lower()
    if base.startswith("requirements") or base == "pyproject.toml":
        declarations = (
            text.splitlines()
            if base != "pyproject.toml"
            else tomllib.loads(text).get("project", {}).get("dependencies", [])
        )
        for line in declarations:
            if not isinstance(line, str) or "://" in line or line.lstrip().startswith(("-", ".")):
                continue
            m = REQ.match(line.strip())
            if m:
                yield "PyPI", m[1], m[2].strip(), "direct", ";" in line
    elif base in {"poetry.lock", "uv.lock"}:
        for package in tomllib.loads(text).get("package", []):
            yield "PyPI", package["name"], "==" + package.get("version", ""), "unclassified", False
    elif base == "pipfile.lock":
        doc = strict_json(text)
        for group in ("default", "develop"):
            for pkg, meta in doc.get(group, {}).items():
                yield "PyPI", pkg, meta.get("version", ""), "unclassified", bool(meta.get("markers"))
    elif base == "metadata":
        msg = Parser().parsestr(text, headersonly=True)
        yield "PyPI", msg.get("Name", ""), "==" + msg.get("Version", ""), "installed-metadata", False
    elif base in {"package.json", "package-lock.json", "npm-shrinkwrap.json"}:
        doc = strict_json(text)
        if base == "package.json":
            for group in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                for pkg, version in doc.get(group, {}).items():
                    yield "npm", pkg, version, "direct", False
        elif "packages" in doc:
            direct = doc["packages"].get("", {})
            roots = set().union(
                *(direct.get(g, {}) for g in ("dependencies", "devDependencies", "optionalDependencies"))
            )
            for path, meta in doc["packages"].items():
                if "node_modules/" in path:
                    pkg = path.rsplit("node_modules/", 1)[-1]
                    yield (
                        "npm",
                        pkg,
                        meta.get("version", ""),
                        "direct" if path == "node_modules/" + pkg and pkg in roots else "transitive",
                        False,
                    )
        else:
            pending = list(doc.get("dependencies", {}).items())
            while pending:
                pkg, meta = pending.pop()
                yield "npm", pkg, meta.get("version", ""), "unclassified", False
                pending.extend(meta.get("dependencies", {}).items())
    elif base == "yarn.lock":
        pkg = None
        for line in text.splitlines():
            if line and not line[0].isspace():
                m = re.match(r'["\x27]?((?:@[^/\s]+/)?[\w.-]+)@', line)
                pkg = m[1] if m else None
            elif pkg:
                m = re.match(r'\s+version:?\s+["\x27]?([\w.+-]+)', line)
                if m:
                    yield "npm", pkg, m[1], "unclassified", False
                    pkg = None
    elif base == "pnpm-lock.yaml":
        for m in re.finditer(
            r"""(?m)^  ['"]?((?:@[\w.-]+/)?[\w.-]+)@([\d.]+)(?:\([^)]*\))?['"]?:\s*$""", text
        ):
            yield "npm", m[1], m[2], "unclassified", False
    elif base.startswith("build.gradle"):
        for m in re.finditer(
            r"""(?:implementation|api|runtimeOnly|testImplementation)\s*\(?\s*["']([\w.-]+):([\w.-]+):([^'"]+)""",
            text,
        ):
            yield "Maven", m[1] + "/" + m[2], m[3], "direct", False


def analyze(name, text, review, budget):
    if not recognized(name):
        return
    for ecosystem, pkg, spec, relation, conditional in inventory(name, text):
        budget.charge("records")
        if not isinstance(pkg, str) or not PACKAGE.fullmatch(pkg) or TOKEN.search(pkg):
            review.limitations.append("Omitted an unsupported package identifier.")
            continue
        version = (
            spec if isinstance(spec, str) and VERSION.fullmatch(spec) and not TOKEN.search(spec) else ""
        )
        pin = version.removeprefix("==") if ecosystem != "PyPI" or version.startswith("==") else ""
        exact = numeric(pin)
        entry = {
            "ecosystem": ecosystem,
            "package": pkg,
            "declared": version or None,
            "version": pin if exact else None,
            "relationship": relation,
            "conditional": conditional,
            "advisory_status": "NO_MATCH_IN_SNAPSHOT",
            "advisories": [],
        }
        if not exact:
            entry["advisory_status"] = "UNKNOWN_INSTALLED_VERSION"
        for adv in catalog():
            if adv["ecosystem"] != ecosystem or pkg.lower() != adv["package"]:
                continue
            status = "POTENTIALLY_AFFECTED" if not exact or conditional else "CONFIRMED_AFFECTED_VERSION"
            if exact and not (numeric(adv["introduced"]) <= exact < numeric(adv["fixed"])):
                status = "NOT_APPLICABLE"
            elif not exact and disjoint_release_range(version, adv["introduced"], adv["fixed"]):
                status = "NOT_APPLICABLE"
            entry.update(advisory_status=status, advisories=[{**adv, "applicability": status}])
            if status != "NOT_APPLICABLE":
                review.flag(
                    "DEP-ADVISORY",
                    "MEDIUM",
                    "CONFIRMED" if status.startswith("CONFIRMED") else "POTENTIAL",
                    f"{adv['id']} applies to {pkg} from {adv['introduced']} up to, excluding, {adv['fixed']}.",
                    "Affected versions may exhaust processing time when handling certain URLs. Deployment exposure requires review.",
                    f"Test a compatible maintained release containing the fix first shipped in {adv['fixed']}.",
                    component=pkg,
                    method="OSV ecosystem interval compared to manifest evidence",
                )
        review.inventory.append(entry)


def severity_vectors(values, advisory_id):
    result = []
    for item in values[:6]:
        vector = item.get("score", "")
        if not isinstance(vector, str) or len(vector) > 240:
            continue
        match = re.fullmatch(r"CVSS:(2\.0|3\.0|3\.1|4\.0)(?:/[A-Z]{1,6}:[A-Z0-9.]{1,4})+", vector)
        if match:
            result.append(
                {
                    "version": match[1],
                    "vector": vector,
                    "source": "https://osv.dev/vulnerability/" + advisory_id,
                }
            )
    return result


def project_lookup(raw):
    """Discard free text, untrusted URLs, unknown IDs and unsupported fields at the adapter boundary."""
    statuses = {"PARTIAL", "QUERIED", "NOT_AUTHORIZED", "BUDGET_EXHAUSTED", "RATE_LIMITED", "UNAVAILABLE"}
    status = raw.get("status")
    if status not in statuses:
        return {"status": "UNAVAILABLE"}
    records = []
    for row in raw.get("records", [])[:24]:
        aid = row.get("id", "")
        if not isinstance(aid, str) or not re.fullmatch(
            r"(?:CVE|PYSEC|MAL)-[0-9]{4}-[0-9]{1,10}|GHSA-[a-z0-9]{4}(?:-[a-z0-9]{4}){2}|OSV-[0-9]{4}-[0-9]+",
            aid,
        ):
            status = "PARTIAL"
            continue
        ranges = []
        for series in row.get("ranges", [])[:8]:
            events = []
            for e in series[:16]:
                events.append(
                    {
                        k: v
                        for k, v in e.items()
                        if k in {"introduced", "fixed", "last_affected", "limit"}
                        and isinstance(v, str)
                        and numeric(v)
                    }
                )
            ranges.append(events)
        scores = severity_vectors([{"score": s.get("vector")} for s in row.get("severity", [])[:6]], aid)
        records.append(
            {
                "id": aid,
                "source": "https://osv.dev/vulnerability/" + aid,
                "ranges": ranges,
                "severity": scores,
            }
        )
    return {"status": status, "records": records}


class OSVProvider:
    """Explicit host-approved public coordinates only. Cache is per assessment/provider instance."""

    def __init__(self, allowed, max_calls=10):
        self.allowed = frozenset(allowed)
        self.remaining = min(10, max(0, max_calls))
        self.cache = {}
        self.http = HttpTransport("https://api.osv.dev", 4)

    async def query(self, package):
        coord = package["ecosystem"], package["package"], package["version"]
        if coord not in self.allowed or not coord[2] or coord[0] not in {"PyPI", "npm"}:
            return {"status": "NOT_AUTHORIZED"}
        if coord in self.cache:
            return self.cache[coord]
        if self.remaining <= 0:
            return {"status": "BUDGET_EXHAUSTED"}
        self.remaining -= 1
        reply = await self.http.request(
            "POST", "/v1/query", {"package": {"ecosystem": coord[0], "name": coord[1]}, "version": coord[2]}
        )
        rows = reply.get("vulns", [])
        if type(rows) is not list:
            raise ValueError("Invalid advisory reply.")
        records = []
        for row in rows[:24]:
            aid = row.get("id", "")
            if not re.fullmatch(r"(?:CVE|GHSA|PYSEC|OSV|MAL)-[A-Za-z0-9-]{4,64}", aid) or row.get(
                "withdrawn"
            ):
                continue
            intervals = []
            for item in row.get("affected", []):
                pkg = item.get("package", {})
                if (pkg.get("ecosystem"), str(pkg.get("name")).lower()) != (coord[0], coord[1].lower()):
                    continue
                for series in item.get("ranges", [])[:8]:
                    if series.get("type") in {"ECOSYSTEM", "SEMVER"}:
                        intervals.append(
                            [
                                {
                                    k: v
                                    for k, v in e.items()
                                    if k in {"introduced", "fixed", "last_affected", "limit"}
                                    and isinstance(v, str)
                                    and numeric(v)
                                }
                                for e in series.get("events", [])[:16]
                            ]
                        )
            records.append(
                {
                    "id": aid,
                    "source": "https://osv.dev/vulnerability/" + aid,
                    "ranges": intervals,
                    "severity": severity_vectors(row.get("severity", []), aid),
                }
            )
        result = {
            "status": "PARTIAL" if reply.get("next_page_token") or len(rows) > 24 else "QUERIED",
            "records": records,
        }
        self.cache[coord] = result
        return result
