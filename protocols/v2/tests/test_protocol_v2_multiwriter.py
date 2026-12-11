import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_multiwriter import HISTORIES, assertions, expected_union, initial_steps, view_sql


class MultiWriterExpectationTests(unittest.TestCase):
    def test_disjoint_partial_keeps_other_writer(self):
        steps = HISTORIES["mw1-disjoint-partial"]["steps"]
        self.assertEqual(expected_union(steps), frozenset("ac"))
        self.assertEqual(expected_union(initial_steps(steps)), frozenset("abc"))

    def test_view_withdraws_to_empty(self):
        self.assertEqual(expected_union(HISTORIES["mw2-disjoint-empty"]["steps"]), frozenset("c"))

    def test_api_withdraws(self):
        self.assertEqual(expected_union(HISTORIES["mw3-api-withdraws"]["steps"]), frozenset("a"))

    def test_overlap_expects_edge_kept_while_one_writer_asserts_it(self):
        for name in ("mw4-overlap-view-last", "mw5-overlap-api-last"):
            steps = HISTORIES[name]["steps"]
            self.assertEqual(assertions(steps), {"w1": frozenset(), "w2": frozenset("a")})
            self.assertEqual(expected_union(steps), frozenset("a"))
            self.assertEqual(HISTORIES[name]["kind"], "characterization")

    def test_overlap_api_withdrawal_expects_view_edge_kept(self):
        for name in ("mw6-overlap-api-withdraws", "mw7-overlap-api-withdraws-view-reruns"):
            steps = HISTORIES[name]["steps"]
            self.assertEqual(assertions(steps), {"w1": frozenset("a"), "w2": frozenset()})
            self.assertEqual(expected_union(steps), frozenset("a"))

    def test_initial_prefix_needs_both_writers(self):
        with self.assertRaises(ValueError):
            initial_steps([("w1", "a"), ("w1", "")])

    def test_view_sql(self):
        self.assertEqual(view_sql("s", ""), "select 42::integer as id")
        self.assertEqual(view_sql("s", "ba"), "select id from s.a union all select id from s.b")


if __name__ == "__main__":
    unittest.main()
