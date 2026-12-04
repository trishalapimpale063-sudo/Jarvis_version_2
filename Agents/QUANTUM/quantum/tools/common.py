"""Helpers shared by tool implementations."""

from typing import Any

from ..contracts import METHOD, TASK_INPUT, bundle, calc, check, finding, fmt
from ..schemas import TaskError
from ..state import Dataset, TaskState


def start(state: TaskState, ds: Dataset | None = None) -> dict:
    return bundle([METHOD, TASK_INPUT] + ([ds.source()] if ds else []))


def srcs(ds: Dataset | None) -> list[str]:
    return ["quantum-method", ds.source_id] if ds else ["quantum-method", "task-input"]


def basis(ds: Dataset | None) -> str:
    return "hypothetical" if ds is not None and ds.meta.get("synthetic") else "actual" if ds is not None else "user_supplied"


def column(ds: Dataset, name: str, kinds: set[str] | None = None) -> str:
    if name not in ds.frame.columns:
        raise TaskError("unknown_column", f"Column '{name}' is not in dataset '{ds.ref}'. Available: {', '.join(map(str, ds.frame.columns[:25]))}.")
    if kinds and ds.meta["columns"][name]["type"] not in kinds:
        raise TaskError("invalid_inputs", f"Column '{name}' is {ds.meta['columns'][name]['type']}; this operation needs {' or '.join(sorted(kinds))}.")
    return name


NUMERIC = {"numeric", "integer", "binary"}
GROUPING = {"categorical", "boolean", "binary", "integer"}


def stat_calc(name: str, value: Any, unit: str, formula: str, inputs: dict, ds: Dataset | None) -> dict:
    return calc(name, value, unit, formula, inputs, basis(ds), srcs(ds))


__all__ = ["start", "srcs", "basis", "column", "stat_calc", "finding", "check", "calc", "fmt", "NUMERIC", "GROUPING"]
