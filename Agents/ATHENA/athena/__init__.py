"""ATHENA academic specialist."""

from .schemas import AgentResult, ExecutionContext, TaskRequest

__version__ = "1.0.0"
__all__ = ["AgentResult", "ExecutionContext", "TaskRequest", "execute_task"]


async def execute_task(request, context=None, gateway=None) -> AgentResult:
    from .agent import execute_task as run

    return await run(request, context, gateway)
