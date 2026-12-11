import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("pilot", Path(__file__).parents[1] / "scripts/pilot.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


class ScoringTests(unittest.TestCase):
    def test_missing_and_extra_are_not_interchanged(self):
        self.assertEqual(pilot.score({("a", "out"), ("b", "out")},
                                    {("a", "out"), ("c", "out")}),
                         {"exact": False, "missing": [("c", "out")], "extra": [("b", "out")]})

    def test_empty_truth_detects_old_edges(self):
        self.assertFalse(pilot.score({("a", "out")}, set())["exact"])
        self.assertTrue(pilot.score(set(), set())["exact"])

    def test_alternate_path_preserves_reachability(self):
        edges = {("a", "b"), ("b", "out"), ("a", "c"), ("c", "out")}
        self.assertEqual(pilot.closure(edges - {("b", "out")}, "a", downstream=True),
                         ["b", "c", "out"])
        self.assertEqual(pilot.closure(edges, "out", downstream=False), ["a", "b", "c"])

    def test_native_mixed_platform_identity_mapping(self):
        from types import SimpleNamespace
        class Aspect:
            upstreams = [SimpleNamespace(dataset="urn:li:dataset:(urn:li:dataPlatform:duckdb,fixture.main.a,DEV)")]
            def to_obj(self):
                return {"test": "raw evidence"}
        class Graph:
            def get_aspect(self, urn, kind):
                if kind.ASPECT_NAME == "status":
                    return SimpleNamespace(removed=False, to_obj=lambda: {"removed": False})
                return Aspect() if ",fixture.main.out," in urn else None
        edges, raw = pilot.snapshot(Graph(), "DEV")
        self.assertEqual(edges, {("a", "out")})
        self.assertEqual(len(raw), 4)

    def test_unknown_upstream_is_not_silently_discarded(self):
        from types import SimpleNamespace
        class Graph:
            def get_aspect(self, urn, kind):
                if kind.ASPECT_NAME == "status":
                    return SimpleNamespace(removed=False, to_obj=lambda: {"removed": False})
                return SimpleNamespace(upstreams=[SimpleNamespace(dataset="unknown")], to_obj=lambda: {})
        with self.assertRaisesRegex(RuntimeError, "Unexpected fixture"):
            pilot.snapshot(Graph(), "DEV")

    def test_missing_entity_cannot_pass_as_empty_lineage(self):
        class Graph:
            def get_aspect(self, urn, _):
                return None
        with self.assertRaisesRegex(RuntimeError, "missing or removed"):
            pilot.snapshot(Graph(), "DEV")


if __name__ == "__main__":
    unittest.main()
