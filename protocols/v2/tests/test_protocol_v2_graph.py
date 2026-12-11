import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_graph import fixture, update, reachable, impact, compare_exact


class GraphTests(unittest.TestCase):
    def test_sizes_and_shapes(self):
        for size in (4, 20, 100, 500):
            for shape in ("chain", "fanout", "diamond"):
                f = fixture(size, shape)
                self.assertEqual(len(f.nodes), size)
                self.assertEqual(len(reachable(f.initial, f.nodes[0])), size - 1)

    def test_replace_preserves_unrelated_edges(self):
        f = fixture(20, "diamond")
        after = update(f.initial, f.target, [], "replace")
        self.assertFalse(any(v == f.target for _, v in after))
        self.assertEqual(after, frozenset(e for e in f.initial if e[1] != f.target))
        self.assertEqual(impact(after, f.initial, f.nodes[0])["false_affected"], [f.target])

    def test_additive_empty_preserves_graph(self):
        f = fixture(4, "chain")
        self.assertEqual(update(f.initial, f.target, [], "additive"), f.initial)

    def test_undetermined_has_no_exact_oracle(self):
        with self.assertRaises(ValueError):
            update(frozenset(), "out", [], "undetermined")

    def test_cycle_terminates(self):
        self.assertEqual(reachable(frozenset({("a", "b"), ("b", "a")}), "a"), {"b"})

    def test_impact_empty_convention(self):
        self.assertEqual(impact(frozenset(), frozenset(), "a")["precision"], 1)
        self.assertEqual(impact(frozenset({("a", "b")}), frozenset(), "a")["recall"], 0)

    def test_exact_scores_missing_and_extra(self):
        result = compare_exact(frozenset({("a", "out")}), frozenset({("b", "out")}))
        self.assertFalse(result["equal"])
        self.assertEqual(result["missing"], [("a", "out")])
        self.assertEqual(result["extra"], [("b", "out")])


class IngestTimeoutTests(unittest.TestCase):
    def test_small_graphs_keep_original_cap(self):
        from protocol_v2_graph import ingest_timeout
        for n in (4, 20, 100):
            self.assertEqual(ingest_timeout(n), 300)

    def test_large_graph_cap_scales(self):
        from protocol_v2_graph import ingest_timeout
        self.assertEqual(ingest_timeout(100), 300)
        self.assertEqual(ingest_timeout(500), 2000)

    def test_case_timeout_fits_job_budget(self):
        from protocol_v2_graph import case_timeout
        self.assertEqual(case_timeout(4, 60), 3600)
        # Job limit for catalog graph jobs is 240 min (protocol-v2-live.yml).
        self.assertLess(case_timeout(500, 60), 240 * 60 - 900)

    def test_rejects_nonpositive_size(self):
        from protocol_v2_graph import ingest_timeout
        with self.assertRaises(ValueError):
            ingest_timeout(0)


if __name__ == "__main__":
    unittest.main()
