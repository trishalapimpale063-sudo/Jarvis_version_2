"""FORGE software engineering specialist."""

__version__ = "1.0.0"

from .agent import execute_task, health
from .schemas import AgentResult, ExecutionContext, TaskRequest

__all__ = ["AgentResult", "ExecutionContext", "TaskRequest", "execute_task", "health"]
