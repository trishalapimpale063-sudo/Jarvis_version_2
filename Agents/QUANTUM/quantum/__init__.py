"""QUANTUM: data science, machine learning and experimental evaluation specialist for JARVIS."""

__version__ = "1.0.0"
__all__ = ["AgentResult", "ExecutionContext", "ResourceBudget", "Status", "TaskRequest", "__version__", "execute_task"]


def __getattr__(name: str):
    # Lazy: `import quantum` (discovery, health checks) does not import pandas/scikit-learn.
    if name == "execute_task":
        from .agent import execute_task

        return execute_task
    if name in {"AgentResult", "ExecutionContext", "ResourceBudget", "Status", "TaskRequest"}:
        from . import schemas

        return getattr(schemas, name)
    raise AttributeError(name)
