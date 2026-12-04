import unittest

from atlas.knowledge import evidence, index, retrieve
from atlas.tools.contracts import OUTPUT, check_schema


class KnowledgeTests(unittest.TestCase):
    def test_retrieval_and_provenance(self):
        hits = retrieve("Explain the difference between revenue and profit")
        self.assertEqual([n["id"] for n in hits], ["revenue-profit"])
        check_schema(evidence(hits), OUTPUT, True)
        self.assertEqual(len({n["category"] for n in index()}), 8)
        self.assertEqual(retrieve("Make a cake"), [])
