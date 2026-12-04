import unittest
from dataclasses import asdict

from atlas.schemas import TaskError, TaskRequest, strict_json


class ProtocolTests(unittest.TestCase):
    def test_roundtrip_and_rejections(self):
        req = TaskRequest("1.0", "t", "atlas", "Explain GDP", "Teach")
        self.assertEqual(TaskRequest.parse(asdict(req)), req)
        for key, bad in [
            ("protocol_version", "2"),
            ("agent_id", "other"),
            ("task_id", "../x"),
            ("deadline_seconds", True),
            ("max_model_calls", -1),
            ("context", []),
            ("allowed_tools", "all"),
            ("max_output_tokens", 3.5),
            ("unknown", 0),
        ]:
            with self.subTest(key=key), self.assertRaises(TaskError):
                TaskRequest.parse(asdict(req) | {key: bad})

    def test_duplicate_fields(self):
        with self.assertRaises(ValueError):
            strict_json('{"a":1,"a":2}')
