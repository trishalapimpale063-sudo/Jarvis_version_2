"""NEXUS: strategic reasoning, decision analysis and cross-agent critical review for JARVIS."""

from .agent import execute_task
from .schemas import AgentResult, ExecutionContext, Status, TaskRequest

__version__ = "1.0.0"
__all__ = ["AgentResult", "ExecutionContext", "Status", "TaskRequest", "__version__", "execute_task"]
