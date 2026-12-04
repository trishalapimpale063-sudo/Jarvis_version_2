"""MUSE creative intelligence specialist."""

__version__ = "1.1.0"


async def execute_task(request, context, gateway=None):
    """Execute one protocol task using only host-granted capabilities."""
    from .agent import execute_task as run

    return await run(request, context, gateway)
