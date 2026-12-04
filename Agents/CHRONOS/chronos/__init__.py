"""CHRONOS operations specialist."""

__version__ = "1.1.0"


async def execute_task(request, context=None, gateway=None):
    from .agent import execute_task as run

    return await run(request, context, gateway)
