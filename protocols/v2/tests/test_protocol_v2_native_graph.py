import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_native_graph import graph_sql
from protocol_v2_graph import fixture, update


class NativeGraphSQLTests(unittest.TestCase):
    def test_empty_view_preserves_identity(self):
        f = fixture(4, "diamond")
        views = {v for _, v in f.initial}
        after = update(f.initial, f.target, [], "replace")
        statements = graph_sql(f.nodes, after, views)
        self.assertEqual(len(statements), 4)
        self.assertEqual(statements[-1], "create or replace view {schema}.n3 as select 42::integer as id")

    def test_diamond_parent_references(self):
        f = fixture(4, "diamond")
        sql = graph_sql(f.nodes, f.initial, {v for _, v in f.initial})[-1]
        self.assertIn("select id from {schema}.n1", sql)
        self.assertIn("select id from {schema}.n2", sql)

    def test_reject_back_edge(self):
        with self.assertRaises(ValueError):
            graph_sql(("n0", "n1"), {("n1", "n0")}, {"n0"})

    def test_reject_unknown_identity(self):
        with self.assertRaises(ValueError):
            graph_sql(("n0", "n1"), {("n0", "n2")}, {"n1"})


if __name__ == "__main__":
    unittest.main()
