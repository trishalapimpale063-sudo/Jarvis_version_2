# JARVIS integration

Discover MUSE through agent.json and load `muse:execute_task`. Install the package into the host's intended environment or use an isolated worker. The function accepts a protocol dictionary or a specialist request dataclass plus a host context. A design task requires the design_package tool in both allowlists.

~~~python
import asyncio
from muse import execute_task
from muse.schemas import ExecutionContext

async def example():
    tools = frozenset({"design_package"})
    request = {
        "protocol_version": "1.0",
        "task_id": "museum-1",
        "agent_id": "muse",
        "query": "Help visitors find the evening exhibitions",
        "objective": "Design the museum visit flow",
        "context": {"mode": "website", "brief": {"pages": ["Visit", "Exhibitions", "Tickets"]}},
        "allowed_tools": sorted(tools),
    }
    result = await execute_task(request, ExecutionContext(allowed_tools=tools), None)
    return result.to_dict()
~~~

Inject the existing gateway and grant model_consult plus model_use when the request explicitly asks for model assistance. A host wrapper should convert its router result to ModelReply, preserving reported tokens. An OpenAI-compatible OmniRoute endpoint can also use the standalone adapter. The production JARVIS router was inspected read-only and was never registered or invoked by these tests.

Use immutable named bytes and file_read for references. To write artifacts, create a Store in a host-controlled directory and set project, artifact_store, artifact_write and prototype_exporter. To access a stored preference, authorize the record ID and the matching memory capability. The agent cannot derive these grants from task text. Supply verified_sources only from the host's trusted dataset workflow.

Use an asyncio.Event in cancel. The caller owns the deadline, budget and retry settings. For replay, retain the original JSON result and content hashes. Design writes use expected-version checks. Preserve completed step receipts if a later step fails.

For direct tools, place an array in context.steps. Each element has tool and inputs. For example, a contrast_calculator step takes foreground and background in HEX. The caller can read tool schemas through the discovery command.

FORGE receives design tokens, responsive layouts, component states, source-asset hashes, accessibility criteria and a proposed validation experiment inside a design package. JARVIS decides whether to dispatch a recommendation. A Visual Hub adapter passes only the native document to the host parser. A dimensioned scene can also be exported using the existing prototype_exporter tool with format `scene-html` and artifact_write permission. The returned HTML opens in a local browser. Embedding that viewer in JARVIS and connecting it to live events require host integration.
