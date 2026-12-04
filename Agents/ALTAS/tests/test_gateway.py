import unittest

from atlas.gateway import (
    MockGateway,
    ModelReply,
    ModelRequest,
    RateLimited,
    request_model,
)
from atlas.schemas import AgentResult, ExecutionContext, TaskRequest


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_counts_and_stream(self):
        class Busy(MockGateway):
            attempts = 0

            async def complete(self, request):
                self.attempts += 1
                if self.attempts == 1:
                    raise RateLimited(0)
                return ModelReply("{}", 8, 2)

        req = TaskRequest("1.0", "test", "atlas", "Explain", "Explain")
        call = ModelRequest([], {}, 5)
        usage = AgentResult("t").usage
        g = Busy()
        self.assertEqual((await request_model(g, call, req, ExecutionContext(), usage)).content, "{}")
        self.assertEqual(
            (usage["model_calls"], usage["input_tokens"], usage["output_tokens"]), (2, 8, 2)
        )
        self.assertEqual([c.content async for c in g.stream(call)], ["{}"])
