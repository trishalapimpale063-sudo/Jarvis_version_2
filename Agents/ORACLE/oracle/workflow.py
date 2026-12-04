"""Async research orchestration. Only trusted host objects can grant capabilities."""

import asyncio
import dataclasses
import hashlib
import json
import re
import time
from datetime import date
from urllib.parse import urlsplit

from .comparison import compare, entities, branch_coverage, corroborated
from .documents import MAX_BYTES
from .gateway import ModelRequest, request_model
from .interpretation import select_passages
from .network import fetch, destination
from .planner import MODES, classify, plan, specialty
from .policy import authorize
from .providers import Filters, LookupProvider, MockProvider, failure_status
from .reader_worker import parse_document
from .records import Index, Source, Evidence, iso, terms
from .registry import ToolRunner
from .reporting import Report, source_record, wire_source
from .schemas import (
    AgentResult,
    TaskRequest,
    ExecutionContext,
    Status,
    TaskError,
    strict_json,
    valid_id,
)
from .storage import Session
from .verification import (
    CURRENT,
    assess_claim,
    assessment,
    citation_candidate,
    contradictions,
    study_details,
    suitable,
    technology_status,
    topic_rows,
    usable,
)


def strings(opts, key, limit=12):
    values = opts.get(key, [])
    if (
        type(values) is not list
        or len(values) > limit
        or not all(isinstance(v, str) and 0 < len(v) <= 1200 for v in values)
    ):
        raise TaskError("invalid_options", f"Invalid {key} list.")
    return values


def options(req):
    opts = req.context
    mode = opts.get("mode", classify(req.objective))
    if not isinstance(mode, str) or mode not in MODES:
        raise TaskError("invalid_mode", "Unknown research mode.")
    for k in ("resume", "use_model", "current", "evidence_graph"):
        if k in opts and type(opts[k]) is not bool:
            raise TaskError("invalid_options", f"Expected boolean {k}.")
    for k in ("claims", "criteria", "entities", "memory_ids", "assumptions", "domains"):
        strings(opts, k)
    domains = tuple(s.lower().rstrip(".") for s in strings(opts, "domains"))
    if any(not re.fullmatch(r"[a-z0-9.-]+", d) for d in domains):
        raise TaskError("invalid_options", "Invalid domain filter.")
    since, until = opts.get("since"), opts.get("until")
    if any(
        d is not None and (not isinstance(d, str) or iso(d) != d)
        for d in (since, until)
    ) or (since and until and since > until):
        raise TaskError("invalid_options", "Invalid publication date interval.")
    language = opts.get("language", "")
    if not isinstance(language, str) or not re.fullmatch(
        r"(?:[a-zA-Z]{2,8}(?:-[a-zA-Z]{2,8})?)?", language
    ):
        raise TaskError("invalid_options", "Invalid language filter.")
    candidates = opts.get("citations", [])
    if (
        type(candidates) is not list
        or len(candidates) > 12
        or any(not isinstance(c, dict) for c in candidates)
    ):
        raise TaskError("invalid_options", "Invalid citation candidates.")
    return mode, Filters(domains, since, until, language)


def extract_claims(objective):
    raw = re.sub(
        r"^(?:please\s+)?(?:fact.check|verify|check)(?:\s+(?:the|this|that))?(?:\s+claim)?\s*[:\-]?\s*",
        "",
        objective,
        flags=re.I,
    )
    raw = re.sub(r"^is it true that\s+", "", raw, flags=re.I).strip(' "\u201c\u201d?')
    question = re.fullmatch(
        r"(does|did) (.+?) (support|include|require|contain|allow|provide) (.+)",
        raw,
        re.I,
    )
    if question:
        raw = f"{question[2]} {question[1].lower()} {question[3]} {question[4]}"
    return [
        v.strip()[:1200] for v in re.split(r"(?<=[.!])\s+|[;\n]", raw) if v.strip()
    ][:8]


def fingerprint(req, host, gateway):
    data = dataclasses.asdict(req)
    data["context"].pop("resume", None)
    auth = (
        sorted(host.allowed_tools),
        sorted(host.permissions),
        host.approved_urls,
        host.allow_discovered_urls,
        host.allow_query_export,
        [(k, hashlib.sha256(v).hexdigest()) for k, v in sorted(host.files.items())],
        id(gateway),
        id(host.authorize_objective),
        tuple(id(p) for p in host.providers),
        id(host.lookup),
        id(host.memory),
        sorted(host.approved_memory_ids),
        host.max_tool_calls,
        host.search_limit,
        host.document_limit,
        host.today.isoformat(),
        host.max_age_days,
        sorted(host.approved_publishers.items()),
        sorted(host.model_excerpt_uris),
        host.model,
        host.retry_limit,
        host.model_timeout,
        host.stream,
    )
    return hashlib.sha256(
        json.dumps([data, auth], sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


class Investigation:
    def __init__(self, req, host, report, state, filters, gateway):
        self.req, self.host, self.report, self.state = req, host, report, state
        self.filters, self.gateway = filters, gateway
        self.tools = ToolRunner(req, host, state)
        self.index = Index()
        self.mode = report.mode
        self.limits = MODES[self.mode]
        self.scope = specialty(req.objective, self.mode)
        self.offline = (
            "offline" in req.constraints
            or "no_research" in req.constraints
            or self.mode == "documents"
        )
        self.current = bool(req.context.get("current") or CURRENT.search(req.objective))
        self.providers = list(host.providers)
        if host.lookup:
            self.providers.append(LookupProvider(host.lookup))
        self.incomplete = False
        self.provider_status = {}
        for s in state.sources.values():
            self.index.add(s)

    def warn(self, message):
        if message not in self.state.warnings and len(self.state.warnings) < 80:
            self.state.warnings.append(message)

    async def plan(self):
        req, host, state = self.req, self.host, self.state
        if state.branches:
            return
        if self.tools.allowed("research_planner"):
            state.branches = await self.tools.call(
                "research_planner",
                {"objective": req.objective, "mode": self.mode},
                lambda objective, mode: plan(
                    objective, mode, strings(req.context, "criteria")
                ),
            )
        else:
            state.branches = [req.objective[:512]]
        if not req.context.get("use_model"):
            return
        if (
            "no_model" in req.constraints
            or self.offline
            or "model_use" not in host.permissions
            or self.gateway is None
            or not host.allow_query_export
            or not suitable(req.objective)
        ):
            self.warn(
                "Model planning unavailable under the supplied gateway and grants. Deterministic branches were used."
            )
            return
        schema = {
            "type": "object",
            "properties": {
                "queries": {
                    "type": "array",
                    "maxItems": 4,
                    "items": {"type": "string", "maxLength": 240},
                }
            },
            "required": ["queries"],
            "additionalProperties": False,
        }
        messages = [
            {
                "role": "system",
                "content": "Suggest short public bibliographic search queries for the objective. Return only the supplied JSON schema. Do not answer the question.",
            },
            {"role": "user", "content": req.objective[:1800]},
        ]
        request = ModelRequest(
            messages,
            schema,
            min(512, req.max_output_tokens),
            host.model,
            (
                {
                    "type": "function",
                    "function": {
                        "name": "suggest_queries",
                        "description": "Propose public search terms",
                        "parameters": schema,
                    },
                },
            ),
        )
        try:
            reply = await request_model(self.gateway, request, req, host, state.usage)
            calls = getattr(reply, "tool_calls", [])
            if calls:
                if len(calls) != 1 or calls[0]["function"]["name"] != "suggest_queries":
                    raise ValueError
                data = strict_json(calls[0]["function"]["arguments"])
            else:
                data = strict_json(reply.content)
            if not isinstance(data, dict) or set(data) != {"queries"}:
                raise ValueError
            proposals = strings(data, "queries", 4)
            if not all(
                len(p) <= 240
                and suitable(p)
                and set(terms(p)) & set(terms(req.objective))
                for p in proposals
            ):
                raise ValueError
            state.branches = list(
                dict.fromkeys([state.branches[0], *proposals, *state.branches[1:]])
            )[: self.limits.branches]
        except (TaskError, ValueError, TypeError, KeyError, IndexError):
            self.warn(
                "Model planning failed validation or exceeded its budget. Deterministic branches were used."
            )

    async def ingest(self, source):
        if not isinstance(source, Source):
            raise ValueError("Search provider returned an invalid source.")
        if source.provider != "local":
            destination(source.uri)
        if not self.filters.admits(source):
            return
        if source.id not in self.index.sources and len(self.index.sources) >= min(
            self.limits.documents, self.host.document_limit
        ):
            self.incomplete = True
            return
        # Resolving the id never grants new access. Even a single-source run deduplicates.
        if self.tools.allowed("source_deduplicator"):
            added = await self.tools.call(
                "source_deduplicator",
                {"source_id": source.id},
                lambda source_id: self.index.add(source),
            )
        else:
            added = self.index.add(source)
        if added:
            self.state.sources = dict(self.index.sources)
            # Capture a citable partial observation before the next I/O or budget check.
            rows = topic_rows(self.index, self.req.objective, 1, self.host.today)
            if rows:
                e = rows[0]
                self.report.add_evidence(self.index, e)

    async def read_files(self):
        if "no_files" in self.req.constraints:
            if self.host.files:
                self.warn("File access disabled by request constraint.")
            return
        for name, data in self.host.files.items():
            key = "file:" + name
            if key in self.state.finished:
                continue
            if self.state.documents >= min(
                self.limits.documents, self.host.document_limit
            ):
                self.incomplete = True
                break
            tool = (
                "pdf_text_extractor"
                if name.lower().endswith(".pdf")
                and self.tools.allowed("pdf_text_extractor")
                else "document_parser"
            )
            if not self.tools.allowed(tool):
                self.warn("Local documents require file_read and a permitted parser.")
                break
            self.state.documents += 1
            try:
                s = await self.tools.call(
                    tool,
                    {"document": name},
                    lambda document: parse_document(document, data),
                )
                await self.ingest(s)
                for issue in s.metadata.get("issues", []):
                    self.warn(issue)
            except TaskError:
                raise
            except Exception as exc:
                reason = (
                    str(exc)
                    if isinstance(exc, ValueError)
                    and type(exc) is ValueError
                    and len(str(exc)) < 120
                    else "Unreadable or unsupported document."
                )
                self.warn(f"Document {name[:160]}: {reason}")
            self.state.finished.add(key)

    async def retrieve(self, urls):
        state = self.state
        if self.offline or not self.tools.allowed("webpage_retriever"):
            if urls:
                self.warn("Web page retrieval unavailable under this mode or grant.")
            return

        async def one(url):
            if state.documents >= min(self.host.document_limit, self.limits.documents):
                self.incomplete = True
                return
            state.documents += 1
            try:

                async def read(url):
                    response, suffix = await fetch(url, domains=self.filters.domains)
                    s = await parse_document(
                        "public-document" + suffix, response.body, response.url, "web"
                    )
                    if s.title.startswith("public-document"):
                        s.title = (
                            urlsplit(response.url).hostname
                            + urlsplit(response.url).path[:180]
                        )
                    s.category = "public_webpage"
                    if response.url.startswith("https://"):
                        for publisher, host in self.host.approved_publishers.items():
                            if urlsplit(response.url).hostname == host:
                                s.organization = publisher
                                s.category = "official_documentation"
                    return s

                s = await self.tools.call("webpage_retriever", {"url": url}, read)
                await self.ingest(s)
            except TaskError:
                raise
            except Exception as exc:
                self.warn(
                    f"Web retrieval {failure_status(exc)} for {urlsplit(url).hostname or 'invalid destination'}."
                )
            state.visited.add(url)
            state.finished.add("url:" + url)

        group = []
        for raw in urls:
            try:
                url = destination(raw, self.filters.domains)
            except (TypeError, ValueError):
                self.warn("A URL failed the destination or domain policy.")
                continue
            if url in state.visited:
                continue
            if state.documents >= min(self.host.document_limit, self.limits.documents):
                self.incomplete = True
                break
            if url not in group:
                group.append(url)
        # Sibling work is always cancelled and joined if the parent exits.
        for i in range(0, len(group), 3):
            tasks = [asyncio.create_task(one(url)) for url in group[i : i + 3]]
            try:
                await asyncio.gather(*tasks)
            finally:
                for t in tasks:
                    if not t.done():
                        t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def search(self):
        state = self.state
        if self.mode == "documents":
            return
        eligible = [
            p
            for p in self.providers
            if (not self.offline or isinstance(p, MockProvider))
        ]
        if not eligible:
            self.warn(
                "No authorized search provider available. Coverage is limited to supplied material."
            )
            return
        if not suitable(self.req.objective):
            self.warn(
                "Query contains sensitive or instruction-like material. External search suppressed."
            )
            return
        new_urls = []
        eligible.sort(
            key=lambda p: 0 if self.mode == "academic" and p.name == "crossref" else 1
        )
        for branch_number, query in enumerate(state.branches):
            if not suitable(query):
                self.warn(
                    "A proposed query contained sensitive or instruction-like text and was withheld."
                )
                continue
            for p in eligible:
                if p.name in state.unavailable:
                    continue
                if not isinstance(p, MockProvider) and not self.host.allow_query_export:
                    self.warn("The host did not grant public query export.")
                    continue
                tool = "academic_lookup" if p.name == "crossref" else "search_provider"
                if not self.tools.allowed(tool):
                    self.warn(
                        f"Search provider {p.name} lacks the required tool or permission."
                    )
                    continue
                key = (p.name, query.casefold())
                if key in state.cache:
                    continue
                if state.searches >= min(self.limits.searches, self.host.search_limit):
                    self.incomplete = True
                    break
                state.searches += 1
                try:

                    async def search_provider(query, provider):
                        async with asyncio.timeout(10):
                            return await p.search(
                                query, min(self.limits.documents, 5), self.filters
                            )

                    records = await self.tools.call(
                        tool, {"provider": p.name, "query": query}, search_provider
                    )
                    self.provider_status[p.name] = (
                        "MOCK_ONLY" if isinstance(p, MockProvider) else "AVAILABLE"
                    )
                    state.cache[key] = []
                    for s in records[:5]:
                        if not isinstance(s, Source) or s.uri.startswith("doc:"):
                            raise ValueError("Invalid provider source.")
                        if not self.filters.admits(s):
                            continue
                        await self.ingest(s)
                        state.cache[key].append(s.id)
                        if s.access == "snippet" and not isinstance(p, MockProvider):
                            new_urls.append(s.uri)
                except TaskError:
                    raise
                except Exception as exc:
                    self.warn(
                        f"{p.name}: {failure_status(exc)}. No further calls to this provider during this run."
                    )
                    self.provider_status[p.name] = failure_status(exc)
                    state.unavailable.add(p.name)
            if self.mode == "quick":
                break
            hits = topic_rows(self.index, self.req.objective, 20, self.host.today)
            independent = {self.index.sources[e.source_id].origin for e in hits} - {""}
            disputed = contradictions(hits, self.index.sources, self.host.today)
            if (
                branch_number + 1 == len(state.branches)
                and self.mode in {"verify", "deep", "academic"}
                and (not hits or disputed)
                and state.searches < min(self.limits.searches, self.host.search_limit)
            ):
                suffix = (
                    "independent corrections and original definitions"
                    if disputed
                    else "original publication alternative terminology"
                )
                followup = f"{self.req.objective[:380]} {suffix}"
                if followup not in state.branches:
                    state.branches.append(followup)
            if (
                len(independent) >= 2
                and not disputed
                and branch_number > 0
                and self.mode == "verify"
            ):
                claims = strings(self.req.context, "claims") or extract_claims(
                    self.req.objective
                )
                if all(
                    assess_claim(
                        c,
                        self.index,
                        self.host.today,
                        self.host.max_age_days,
                        self.current,
                    ).status
                    in {"SUPPORTED", "CONTRADICTED"}
                    for c in claims
                ):
                    break
            if len(state.sources) >= min(
                self.host.document_limit, self.limits.documents
            ):
                break
        if self.host.allow_discovered_urls:
            await self.retrieve(new_urls)

    async def analyze(self):
        host, req, r = self.host, self.req, self.report
        idx = self.index
        if self.tools.allowed("local_knowledge_retrieval"):
            rows = await self.tools.call(
                "local_knowledge_retrieval",
                {"query": req.objective},
                lambda query: topic_rows(idx, query, self.limits.excerpts, host.today),
            )
        else:
            rows = []
        if (
            req.context.get("use_model")
            and not self.offline
            and self.gateway
            and "model_use" in host.permissions
            and "no_model" not in req.constraints
            and host.allow_query_export
            and host.model_excerpt_uris
            and suitable(req.objective)
        ):
            try:
                rows = await select_passages(
                    rows, idx, req.objective, req, host, self.gateway, self.state.usage
                )
            except (TaskError, ValueError, TypeError, KeyError):
                self.warn(
                    "Model passage selection failed. Deterministic ranking was retained."
                )
        self.report.evidence.clear()
        if self.mode == "verify" or req.context.get("claims"):
            claims = strings(req.context, "claims")
            if not claims and self.tools.allowed("claim_extractor"):
                claims = await self.tools.call(
                    "claim_extractor", {"objective": req.objective}, extract_claims
                )
            for claim in claims:
                if not self.tools.allowed("evidence_classifier"):
                    self.warn("Claim verification was not granted.")
                    break

                def check(claim):
                    v = assess_claim(
                        claim, idx, host.today, host.max_age_days, self.current
                    )
                    return {
                        "claim": claim,
                        "status": v.status,
                        "reason": v.reason,
                        **{
                            k: [r.add_evidence(idx, row) for row in getattr(v, k)]
                            for k in ("supports", "opposes", "contextual")
                        },
                    }

                v = await self.tools.call(
                    "evidence_classifier", {"claim": claim}, check
                )
                r.claims.append(v)
                ids = list(
                    dict.fromkeys(
                        r.evidence[e]["source_id"]
                        for k in ("supports", "opposes", "contextual")
                        for e in v[k]
                    )
                )
                if ids:
                    r.result.findings.append(
                        {
                            "text": f"[{v['status']}] {claim} {v['reason']}",
                            "source_ids": ids,
                        }
                    )
                r.result.verification.append(
                    {
                        "check": "claim_verification",
                        "status": {"SUPPORTED": "passed", "CONTRADICTED": "failed"}.get(
                            v["status"], "qualified"
                        ),
                        "detail": f"{claim} — {v['status']}. {v['reason']}",
                    }
                )
        else:
            for row in rows:
                r.add_evidence(idx, row)
                lim = idx.sources[row.source_id].access
                r.result.findings.append(
                    {
                        "text": f"[Source claim, {lim}] {row.text} ({row.location})",
                        "source_ids": [row.source_id],
                    }
                )
        for source in idx.sources.values():
            if self.tools.allowed("source_metadata"):
                s = await self.tools.call(
                    "source_metadata",
                    {"source_id": source.id},
                    lambda source_id: source_record(
                        source, assessment(source, host.today, host.max_age_days)
                    ),
                )
                r.catalog[source.id] = s
            if self.scope == "academic" and usable(source, host.today):
                r.studies[source.id] = study_details(source)
        for e in rows:
            s = idx.sources[e.source_id]
            if self.scope == "technology":
                r.technology.append(
                    {
                        "source_id": s.id,
                        "evidence_id": r.add_evidence(idx, e),
                        "classification": technology_status(s, e.text),
                        "published": s.published,
                        "announced": s.event,
                        "effective": s.effective,
                        "last_checked": s.retrieved,
                    }
                )
        if self.tools.allowed("contradiction_analyzer"):
            relevant = idx.search(req.objective, 100)
            for v in r.claims:
                relevant.extend(
                    Evidence(e["source_id"], e["location"], e["text"])
                    for k in ("supports", "opposes")
                    for eid in v[k]
                    if (e := r.evidence.get(eid))
                )
            pairs = await self.tools.call(
                "contradiction_analyzer",
                {"query": req.objective},
                lambda query: contradictions(relevant, idx.sources, host.today),
            )
            for pair in pairs:
                a, b = pair["left"], pair["right"]
                r.conflicts.append(
                    {
                        **pair,
                        "left": r.add_evidence(idx, a),
                        "right": r.add_evidence(idx, b),
                    }
                )
                r.result.findings.append(
                    {
                        "text": f"[Unresolved disagreement] {a.text} / {b.text} {pair['reason']}",
                        "source_ids": [a.source_id, b.source_id],
                    }
                )
        criteria = strings(req.context, "criteria")
        if not criteria and re.search(
            r"\b(compare|versus|trade.off|difference)\b", req.objective, re.I
        ):
            criteria = (
                ["methodology", "limitations"]
                if self.scope == "academic"
                else ["capabilities", "performance", "limitations"]
            )
        if criteria and self.tools.allowed("document_comparison"):
            subjects = entities(req.objective, strings(req.context, "entities"))
            r.comparison = await self.tools.call(
                "document_comparison",
                {"criteria": criteria},
                lambda criteria: compare(
                    idx, req.objective, criteria, subjects, host.today, r.add_evidence
                ),
            )
        for c in req.context.get("citations", []):
            if not self.tools.allowed("citation_validator"):
                self.warn(
                    "Candidate citations could not be validated under the supplied grants."
                )
                break
            passed = await self.tools.call(
                "citation_validator",
                {"candidate": c},
                lambda candidate: citation_candidate(idx, candidate, host.today),
            )
            r.result.verification.append(
                {
                    "check": "candidate_citation",
                    "status": "passed" if passed else "failed",
                    "detail": "Exact source, location, passage and proposition match."
                    if passed
                    else "Reference or supporting relationship could not be verified.",
                }
            )
        r.branches = [
            branch_coverage(q, req.objective, r.evidence) for q in self.state.branches
        ]
        if not r.claims:
            r.result.findings[:0] = list(corroborated(r.evidence, idx.sources))
        if self.tools.allowed("report_generator"):
            r.graph = await self.tools.call(
                "report_generator",
                {"question": req.objective},
                lambda question: (
                    r.graph_data()
                    if req.context.get("evidence_graph", True)
                    else {"nodes": [], "edges": []}
                ),
            )
        self.state.bundle = {
            "branches": r.branches,
            "verdicts": r.claims,
            "conflicts": r.conflicts,
        }

    async def run(self):
        await authorize(self.req, self.host)
        await self.plan()
        await self.read_files()
        await self.retrieve(self.host.approved_urls)
        await self.search()
        memory_ids = strings(self.req.context, "memory_ids")
        if (
            memory_ids
            and self.host.memory
            and self.tools.allowed("memory_lookup")
            and self.mode != "documents"
        ):
            items = await self.tools.call(
                "memory_lookup",
                {"ids": memory_ids},
                lambda ids: self.host.memory.export(
                    set(ids) & self.host.approved_memory_ids
                ),
            )
            self.report.diagnostics["memory"] = [
                {k: v for k, v in i.items() if k != "payload"} for i in items
            ]
            for item in items:
                summary = (
                    item["payload"].get("summary")
                    if isinstance(item["payload"], dict)
                    else None
                )
                if isinstance(summary, str) and suitable(summary):
                    self.report.result.assumptions.append(
                        f"Prior research ({item['id']}, saved {item['saved']}, requires re-verification): {summary[:500]}"
                    )
        await self.analyze()

    def finalize(self):
        r, state = self.report, self.state
        result = r.result
        if result.status == Status.BLOCKED:
            return
        for s in self.index.sources.values():
            r.catalog.setdefault(
                s.id, source_record(s, ["Detailed assessment unavailable."])
            )
        result.sources = [wire_source(s) for s in r.catalog.values()]
        if not result.findings and result.status in {Status.CANCELLED, Status.PARTIAL}:
            for e in list(r.evidence.values())[:2]:
                result.findings.append(
                    {
                        "text": "[Partial source observation] " + e["text"],
                        "source_ids": [e["source_id"]],
                    }
                )
        if self.incomplete:
            self.warn("Research scope reached its search or document budget.")
        covered = bool(result.findings)
        if not covered:
            self.warn(
                "No eligible passages answered the question. Metadata and discovery snippets alone cannot establish a factual finding."
            )
        unresolved = any(
            c["status"] not in {"SUPPORTED", "CONTRADICTED"} for c in r.claims
        )
        if self.mode == "verify" and not r.claims:
            self.warn("No claim received a verification verdict.")
        if r.conflicts:
            self.warn("Source disagreement remains unresolved.")
        if self.current and self.scope == "technology" and r.technology:
            dated_sources = {t["source_id"] for t in r.technology}
            for sid in sorted(dated_sources):
                s = self.index.sources[sid]
                if s.event or s.effective:
                    result.findings.append(
                        {
                            "text": f"[Release timeline] Publication {s.published or 'unknown'}. Announcement {s.event or 'unknown'}. Availability or effective date {s.effective or 'unknown'}. Retrieved {s.retrieved}.",
                            "source_ids": [sid],
                        }
                    )
        if self.current and not r.claims:
            dated = [self.index.sources[e["source_id"]] for e in r.evidence.values()]
            if not any(
                s.published
                and 0
                <= (self.host.today - date.fromisoformat(s.published)).days
                <= self.host.max_age_days
                for s in dated
            ):
                self.warn(
                    "Current validity could not be established within the task freshness window."
                )
        if re.search(
            r"\b(medical treatment|diagnos\w+|legal advice|investment advice|invest my|prescri\w+)\b",
            self.req.objective,
            re.I,
        ):
            self.warn(
                "For an individual decision, take the cited evidence to a qualified professional."
            )
        result.limitations = list(dict.fromkeys([*result.limitations, *state.warnings]))
        if result.status == Status.COMPLETED and (
            not covered or unresolved or result.limitations
        ):
            result.status = Status.PARTIAL
        if r.claims:
            summary = " ".join(f"{c['status']}: {c['claim']}" for c in r.claims[:3])
        elif r.conflicts:
            summary = result.findings[-1]["text"]
        elif result.findings:
            f = result.findings[0]
            summary = (
                f["text"] + " " + " ".join("[" + sid + "]" for sid in f["source_ids"])
            )
        else:
            summary = "Insufficient evidence to answer the research question."
        if result.errors:
            summary += f" {result.errors[0]['message']}"
        result.summary = summary[:3500]
        r.methodology = [
            f"{self.mode.capitalize()} research across {len(state.branches)} planned branch(es).",
            f"Examined {len(r.catalog)} distinct source record(s). Claim checks use exact, scope-preserving passage comparisons.",
        ]
        if "no_delegation" not in self.req.constraints and self.mode in {
            "deep",
            "academic",
            "standard",
        }:
            agent = {
                "business": "titan",
                "technology": "forge",
                "academic": "athena",
            }.get(self.scope)
            if agent:
                result.suggested_next_steps.append(
                    {
                        "type": "delegation_suggestion",
                        "agent_id": agent,
                        "objective": "Review the cited evidence and unresolved questions for: "
                        + self.req.objective[:280],
                    }
                )
        result.assumptions.extend(strings(self.req.context, "assumptions"))
        if self.req.context.get("evidence_graph", True):
            r.graph = r.graph_data()
        r.diagnostics.update(
            {
                "search_calls": state.searches,
                "documents_attempted": state.documents,
                "tool_calls": len(state.usage["tools"]),
                "remaining_tool_calls": max(
                    0, self.host.max_tool_calls - len(state.usage["tools"])
                ),
                "remaining_model_calls": max(
                    0, self.req.max_model_calls - state.usage["model_calls"]
                ),
                "unresolved_branches": [
                    b["question"] for b in r.branches if not b["relevant_evidence"]
                ],
                "provider_status": dict(self.provider_status),
            }
        )
        result.usage = {**state.usage, "tools": list(state.usage["tools"])}
        state.bundle.update(
            {
                "status": result.status,
                "verdicts": r.claims,
                "conflicts": r.conflicts,
                "branches": r.branches,
                "remaining_tool_calls": r.diagnostics["remaining_tool_calls"],
                "remaining_model_calls": r.diagnostics["remaining_model_calls"],
            }
        )


async def research(request, context, gateway=None):
    tick = time.perf_counter()
    start = time.monotonic()
    identifier = (
        request.get("task_id")
        if isinstance(request, dict)
        else getattr(request, "task_id", None)
    )
    result = AgentResult(identifier if valid_id(identifier) else "invalid-request")
    report = Report(result)
    inv = state = store = None
    worker = watch = None
    try:
        req = TaskRequest.parse(request)
        host = ExecutionContext.adopt(context)
        report.question = req.objective
        report.mode, filters = options(req)
        if (
            len(host.files) > 64
            or any(
                not isinstance(k, str)
                or len(k) > 500
                or not isinstance(v, bytes)
                or len(v) > MAX_BYTES
                for k, v in host.files.items()
            )
            or sum(map(len, host.files.values())) > 16_000_000
        ):
            raise TaskError(
                "files", "Host snapshot exceeds the input limits.", Status.BLOCKED
            )
        if host.checkpoints is not None:
            sig = fingerprint(req, host, gateway)
            try:
                state = host.checkpoints.begin(
                    req.task_id,
                    sig,
                    req.deadline_seconds,
                    req.context.get("resume", False),
                )
            except ValueError as exc:
                raise TaskError("checkpoint", str(exc), Status.BLOCKED) from exc
            store = host.checkpoints
        elif req.context.get("resume"):
            raise TaskError(
                "checkpoint",
                "An authorized checkpoint store is required.",
                Status.BLOCKED,
            )
        else:
            state = Session("", start + req.deadline_seconds)
        if not state.usage:
            state.usage = result.usage
        result.usage = state.usage
        inv = Investigation(req, host, report, state, filters, gateway)
        if host.cancel and host.cancel.is_set():
            raise TaskError("cancelled", "Research was cancelled.", Status.CANCELLED)
        worker = asyncio.create_task(inv.run())
        pending = {worker}
        if host.cancel:
            watch = asyncio.create_task(host.cancel.wait())
            pending.add(watch)
        done, _ = await asyncio.wait(
            pending,
            timeout=max(0, state.deadline - time.monotonic()),
            return_when=asyncio.FIRST_COMPLETED,
        )
        if watch and watch in done:
            raise TaskError("cancelled", "Research was cancelled.", Status.CANCELLED)
        if worker not in done:
            raise TaskError("deadline", "Research deadline reached.", Status.PARTIAL)
        await worker
        result.status = Status.COMPLETED
    except TaskError as exc:
        result.status = exc.status
        result.errors.append({"code": exc.code, "message": str(exc)})
        result.summary = str(exc)
    except asyncio.CancelledError:
        result.status = Status.CANCELLED
        result.errors.append(
            {"code": "cancelled", "message": "Research was cancelled."}
        )
    except Exception:
        result.status = Status.FAILED
        result.errors.append(
            {
                "code": "internal",
                "message": "Research component failed validation or execution.",
            }
        )
        result.summary = result.errors[0]["message"]
    finally:
        for task in (worker, watch):
            if task and not task.done():
                task.cancel()
        await asyncio.gather(*(t for t in (worker, watch) if t), return_exceptions=True)
        try:
            if inv:
                inv.finalize()
        finally:
            if store:
                store.release(result.task_id, result.status == Status.CANCELLED)
        report.diagnostics["elapsed_seconds"] = round(time.perf_counter() - tick, 6)
    return report
