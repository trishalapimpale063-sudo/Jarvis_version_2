"""TITAN business intelligence specialist for the JARVIS multi-agent system."""

__version__ = "1.0.0"


async def execute_task(request, context, gateway=None):  # type: ignore[no-untyped-def]
    """Run one protocol v1 task under the supplied host authority (lazy import keeps startup light)."""
    from .agent import execute_task as run

    return await run(request, context, gateway)
