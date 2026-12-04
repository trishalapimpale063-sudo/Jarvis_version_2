"""Public specialist entry point."""

from .schemas import AgentResult, ExecutionContext, TaskRequest

__all__ = ["execute_task", "AgentResult", "ExecutionContext", "TaskRequest"]

__version__ = "1.0.0"


async def execute_task(request, context, gateway=None) -> AgentResult:
    from .workflow import research

    return (await research(request, context, gateway)).result
