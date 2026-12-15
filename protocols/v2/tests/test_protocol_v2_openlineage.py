import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import metamorphic_native as native
from protocol_v2_openlineage import matched_relations


class MatchedEventTests(unittest.TestCase):
    def events(self, pattern):
        return native.ol_events("test", "r1", pattern, iter(["2026-01-01T00:00:00Z",
                                                            "2026-01-01T00:00:01Z"]))

    def test_matched_lifecycle_outputs(self):
        a = self.events("inputs_in_start")
        b = self.events("matched_inputs_in_complete")
        self.assertEqual([x["eventType"] for x in a], ["START", "COMPLETE"])
        self.assertEqual([x["eventType"] for x in a], [x["eventType"] for x in b])
        self.assertEqual([x["outputs"] for x in a], [x["outputs"] for x in b])
        self.assertEqual(a[0]["inputs"], b[1]["inputs"])
        self.assertEqual(a[1]["inputs"], b[0]["inputs"])
        self.assertEqual(a[0]["run"]["runId"], a[1]["run"]["runId"])

    def test_omission_distinct_from_empty(self):
        self.assertNotIn("inputs", self.events("inputs_omitted_complete")[1])
        self.assertEqual(self.events("inputs_in_start")[1]["inputs"], [])

    def test_candidate_relations(self):
        self.assertEqual([r.id for r in matched_relations()], ["MR9d", "MR9e"])


if __name__ == "__main__":
    unittest.main()
