import asyncio
from datetime import date

from oracle import ExecutionContext
from oracle.registry import REGISTRY
from oracle.workflow import research


def request(objective="Verify Orchid supports offline indexing.", **kwargs):
    return (
        dict(
            protocol_version="1.0",
            task_id="case",
            agent_id="oracle",
            query=objective,
            objective=objective,
            allowed_tools=list(REGISTRY),
        )
        | kwargs
    )


def host(**kwargs):
    return ExecutionContext(
        **(
            dict(
                allowed_tools=frozenset(REGISTRY),
                permissions=frozenset({"file_read", "research_read"}),
                today=date(2026, 11, 30),
            )
            | kwargs
        )
    )


def run(req=None, h=None, gateway=None):
    return asyncio.run(research(req or request(), h or host(), gateway))
