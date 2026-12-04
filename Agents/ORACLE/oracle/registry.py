"""Tool descriptors and runtime validation at every caller-selectable tool boundary."""

import inspect
import time
from dataclasses import dataclass

from .schemas import Status, TaskError


TESTS = {
    "research_planner": "test_research.Research.test_model_rate_retry_and_counts",
    "document_parser": "test_research.Research.test_document_only_graph_and_conflict",
    "pdf_text_extractor": "test_boundaries.Documents.test_pdf_unreadable_page_keeps_other_evidence",
    "search_provider": "test_research.Research.test_outage_uses_local",
    "academic_lookup": "test_research.Research.test_provider_normalization",
    "webpage_retriever": "test_boundaries.Network.test_lookup_wiki_and_webpage_workflow",
    "source_deduplicator": "test_research.Research.test_filters_and_index_update",
    "local_knowledge_retrieval": "test_research.Research.test_academic_comparison",
    "source_metadata": "test_research.Research.test_current_release_dates",
    "claim_extractor": "test_research.Research.test_outage_uses_local",
    "evidence_classifier": "test_research.Research.test_all_reference_labels_and_relationships",
    "citation_validator": "test_research.Research.test_citation_candidates",
    "contradiction_analyzer": "test_research.Research.test_document_only_graph_and_conflict",
    "document_comparison": "test_research.Research.test_academic_comparison",
    "report_generator": "test_research.Research.test_document_only_graph_and_conflict",
    "memory_lookup": "test_research.Research.test_memory_scope_versioning_and_retention",
}


@dataclass(frozen=True)
class Tool:
    name: str
    permission: str
    fields: dict
    output: type
    description: str

    def describe(self):
        types = {
            str: "string",
            list: "array",
            dict: "object",
            int: "integer",
            bool: "boolean",
        }
        from .records import Source

        out = "object" if self.output is Source else types[self.output]
        return {
            "name": self.name,
            "description": self.description,
            "permission": self.permission,
            "input_schema": {
                "type": "object",
                "properties": {k: {"type": types[v]} for k, v in self.fields.items()},
                "additionalProperties": False,
                "required": list(self.fields),
            },
            "output_schema": {"type": out},
            "timeout": "remaining task deadline; network 8s; binary parser 12s",
            "test_coverage": TESTS[self.name],
            "resource_limits": {
                "input_characters": 12000,
                "tool_calls": "host cap",
                "source_bytes": 3000000,
            },
            "error_handling": "structured failure or partial evidence",
            "verification": "validated result type and source provenance",
        }


from .records import Source

SPECS = [
    Tool(
        "research_planner",
        "",
        {"objective": str, "mode": str},
        list,
        "Generate bounded research branches.",
    ),
    Tool(
        "document_parser",
        "file_read",
        {"document": str},
        Source,
        "Parse one authorized document.",
    ),
    Tool(
        "pdf_text_extractor",
        "file_read",
        {"document": str},
        Source,
        "Extract text and PDF page locations.",
    ),
    Tool(
        "search_provider",
        "research_read",
        {"query": str, "provider": str},
        list,
        "Search a host-injected discovery service.",
    ),
    Tool(
        "academic_lookup",
        "research_read",
        {"query": str, "provider": str},
        list,
        "Discover scholarly metadata and deposited abstracts.",
    ),
    Tool(
        "webpage_retriever",
        "web_read",
        {"url": str},
        Source,
        "Read eligible public content through a pinned connection.",
    ),
    Tool(
        "source_deduplicator",
        "",
        {"source_id": str},
        bool,
        "Index distinct authorized content.",
    ),
    Tool(
        "local_knowledge_retrieval",
        "",
        {"query": str},
        list,
        "Rank cited passages in the task index.",
    ),
    Tool(
        "source_metadata",
        "",
        {"source_id": str},
        dict,
        "Assess identity, access, freshness and source limitations.",
    ),
    Tool(
        "claim_extractor",
        "",
        {"objective": str},
        list,
        "Extract declarative verification targets.",
    ),
    Tool(
        "evidence_classifier",
        "",
        {"claim": str},
        dict,
        "Compare an atomic claim with eligible source passages.",
    ),
    Tool(
        "citation_validator",
        "",
        {"candidate": dict},
        bool,
        "Check a citation against its source, passage and claim.",
    ),
    Tool(
        "contradiction_analyzer",
        "",
        {"query": str},
        list,
        "Compare scope-matched statements from different documents.",
    ),
    Tool(
        "document_comparison",
        "",
        {"criteria": list},
        list,
        "Collect attributable evidence for each comparison criterion.",
    ),
    Tool(
        "report_generator",
        "",
        {"question": str},
        dict,
        "Build the structured report and evidence graph.",
    ),
    Tool(
        "memory_lookup",
        "memory_read",
        {"ids": list},
        list,
        "Read explicitly selected records from the host scope.",
    ),
]
REGISTRY = {t.name: t for t in SPECS}


class ToolRunner:
    def __init__(self, req, host, state):
        self.req, self.host, self.state = req, host, state

    def allowed(self, name):
        tool = REGISTRY[name]
        return (
            name in self.req.allowed_tools
            and name in self.host.allowed_tools
            and (not tool.permission or tool.permission in self.host.permissions)
        )

    async def call(self, name, args, handler):
        tool = REGISTRY[name]
        if not self.allowed(name):
            raise TaskError(
                "permission_denied",
                f"Missing tool or host grant for {name}.",
                Status.BLOCKED,
            )
        if (
            set(args) != set(tool.fields)
            or any(type(args[k]) is not t for k, t in tool.fields.items())
            or len(str(args)) > 12000
        ):
            raise TaskError("tool_input", f"Invalid arguments for {name}.")
        if self.host.cancel and self.host.cancel.is_set():
            raise TaskError("cancelled", "Research was cancelled.", Status.CANCELLED)
        if time.monotonic() >= self.state.deadline:
            raise TaskError("deadline", "Research deadline reached.", Status.PARTIAL)
        if len(self.state.usage["tools"]) >= min(self.host.max_tool_calls, 256):
            raise TaskError(
                "tool_budget", "Tool-call budget exhausted.", Status.PARTIAL
            )
        if getattr(self.host, "admit_tool", None):
            self.host.admit_tool(name)
        self.state.usage["tools"].append(name)
        value = handler(**args)
        if inspect.isawaitable(value):
            value = await value
        if not isinstance(value, tool.output):
            raise TaskError(
                "tool_output",
                f"{name} returned an invalid output type.",
                Status.PARTIAL,
            )
        return value
