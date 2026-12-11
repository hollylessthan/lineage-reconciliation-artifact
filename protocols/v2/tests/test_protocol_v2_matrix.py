import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_matrix import cases, command, manifest, plan


class MatrixTests(unittest.TestCase):
    def test_unique_case_ids(self):
        rows = cases()
        self.assertEqual(len(rows), len({r["id"] for r in rows}))
        self.assertEqual(manifest()["candidate_repetitions"], sum(r["reps"] for r in rows))

    def test_matched_graph_matrix(self):
        rows = cases()
        a = {(r["size"], r["shape"], r["revision"]) for r in rows
             if r["kind"] == "graph" and r["catalog"] == "datahub" and r["contract"] == "replace"}
        b = {(r["size"], r["shape"], r["revision"]) for r in rows
             if r["kind"] == "graph" and r["catalog"] == "openmetadata"}
        self.assertEqual(a, b)

    def test_event_command(self):
        row = next(r for r in cases() if r["kind"] == "event")
        self.assertIn("v2-events", command(row, "http://localhost:1", Path("out"), 1))
        with self.assertRaises(ValueError):
            command(row, "http://localhost:1", Path("out"), row["reps"] + 1)

    def test_plan(self):
        full = plan()
        self.assertEqual(sum(len(v) for v in full.values()), manifest()["candidate_repetitions"])
        one = plan(["event-marquez-ol"], reps=2)
        self.assertEqual(one, {"datahub": [], "openmetadata": [],
                               "marquez": [{"case": "event-marquez-ol", "rep": 1}, {"case": "event-marquez-ol", "rep": 2}]})
        with self.assertRaises(ValueError):
            plan(["nope"])


if __name__ == "__main__":
    unittest.main()
