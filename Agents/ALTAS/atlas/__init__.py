"""ATLAS financial intelligence agent."""

__version__ = "1.0.0"


async def execute_task(request, context, gateway=None):
    """Run one protocol v1 task under the supplied host authority."""
    from .agent import execute_task as run

    return await run(request, context, gateway)
