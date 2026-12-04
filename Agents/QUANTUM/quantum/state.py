"""Per-task state shared by tools: loaded datasets, tool outputs, deadline and cancellation."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from .schemas import ExecutionContext, Status, TaskError, TaskRequest


@dataclass
class Dataset:
    """A parsed, read-only analysis view of a host-supplied dataset. The original bytes are never modified."""

    ref: str
    frame: Any  # pandas.DataFrame
    meta: dict

    @property
    def source_id(self) -> str:
        return f"dataset-{self.ref}"

    def source(self) -> dict:
        m = self.meta
        sampled = f" Analysis used a seeded random sample of {m['rows_loaded']} of {m['rows_total']} rows." if m.get("sampled") else ""
        synthetic = " SYNTHETIC DATA: generated, not observed." if m.get("synthetic") else ""
        return {
            "id": self.source_id,
            "name": f"Dataset '{m['name']}' ({m['format']}, {m['rows_total']} rows x {m['n_columns']} columns, sha256 {m['sha256'][:16]})",
            "date": m.get("collected"),
            "url": None,
            "kind": "synthetic_dataset" if m.get("synthetic") else "dataset",
            "limitation": ("Host-supplied data. QUANTUM did not verify how it was collected or whether it is representative." + sampled + synthetic)[:20000],
        }

    def add_transformation(self, entry: dict) -> None:
        self.meta.setdefault("transformations", []).append(entry)


@dataclass
class TaskState:
    req: TaskRequest
    ctx: ExecutionContext
    gateway: Any = None
    usage: dict = field(default_factory=dict)
    datasets: dict[str, Dataset] = field(default_factory=dict)
    outputs: dict[str, list] = field(default_factory=dict)  # tool name -> [meta, ...]
    started: float = field(default_factory=time.monotonic)

    @property
    def deadline(self) -> float:
        return self.started + self.req.deadline_seconds

    def remaining(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def checkpoint(self) -> None:
        """Cooperative stop point used between internal stages of long tools."""
        if self.ctx.cancel is not None and self.ctx.cancel.is_set():
            raise asyncio.CancelledError
        if time.monotonic() >= self.deadline:
            raise TimeoutError

    def dataset(self, ref: str) -> Dataset:
        if ref not in self.datasets:
            raise TaskError("missing_dataset", f"Dataset '{ref}' is not loaded. Load it with dataset_loader first (or supply context.dataset).")
        return self.datasets[ref]

    def granted(self, permission: str) -> bool:
        return permission in self.ctx.permissions

    def require(self, permission: str, why: str) -> None:
        if permission not in self.ctx.permissions:
            raise TaskError("permission_denied", f"The host permission {permission} is required to {why}.", Status.BLOCKED)

    def last(self, tool: str) -> Any:
        items = self.outputs.get(tool)
        return items[-1] if items else None
