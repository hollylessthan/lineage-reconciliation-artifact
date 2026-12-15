import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_faults import seeds


class FaultTests(unittest.TestCase):
    def test_equivalent_seeds_not_counted(self):
        initial = {("a", "out")}
        results = {s.name: s for s in seeds(initial, set(), "out", ("c", "out"))}
        self.assertTrue(results["retain_withdrawn"].changed)
        self.assertFalse(results["drop_expected"].changed)
        self.assertEqual(results["unexpected_extra"].edges, {("c", "out")})

    def test_partial_withdrawal(self):
        old = {("a", "out"), ("b", "out"), ("c", "out")}
        new = {("a", "out")}
        results = {s.name: s for s in seeds(old, new, "out", ("d", "out"))}
        self.assertEqual(results["retain_one_withdrawn"].edges, {("a", "out"), ("b", "out")})


if __name__ == "__main__":
    unittest.main()
