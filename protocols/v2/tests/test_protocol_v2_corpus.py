import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_corpus import candidate_manifest, deduplicate, fingerprint


class CorpusTests(unittest.TestCase):
    def test_history_order_independent(self):
        a, b, c = ("a" * 40, "b" * 40, "c" * 40)
        self.assertEqual(fingerprint([a, b]), fingerprint([b, a]))
        self.assertNotEqual(fingerprint([a, b]), fingerprint([a, c]))

    def test_full_denominator(self):
        key = fingerprint(["a" * 40])
        rows = [{"repo": "a/one", "rank": 1, "active": True, "history_fingerprint": key},
                {"repo": "b/copy", "rank": 2, "active": True, "history_fingerprint": key},
                {"repo": "c/fail", "rank": 3, "error": "clone failed"}]
        report = deduplicate(rows)
        self.assertEqual(report["candidate_count"], 3)
        self.assertEqual(report["unique_active_count"], 1)
        self.assertEqual(report["duplicate_groups"][0]["representative"], "a/one")
        self.assertEqual(len(report["excluded"]), 1)

    def test_manifest_preserves_search_order(self):
        result = candidate_manifest([{"repo": "z/repo"}, {"repo": "a/repo"}],
                                    query="filename:dbt_project.yml", timestamp="2026-12-08T00:00:00Z")
        self.assertEqual(result["candidates"][0], {"rank": 1, "repo": "z/repo"})

    def test_invalid_fingerprint(self):
        with self.assertRaises(ValueError):
            fingerprint([])


if __name__ == "__main__":
    unittest.main()
