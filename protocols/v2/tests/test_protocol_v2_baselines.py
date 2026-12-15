import sys
import unittest
from pathlib import Path
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_baselines import Observation, evaluate, classify


class BaselineTests(unittest.TestCase):
    def setUp(self):
        a, b = frozenset({("a", "out")}), frozenset({("b", "out")})
        self.o = Observation("additive", a, b, a | b, a | b, a | b, a | b)

    def test_valid_accumulation(self):
        results = evaluate(self.o)
        self.assertEqual(results["conditioned"], "holds")
        self.assertEqual(results["unconditional"], "alarm")
        self.assertEqual(classify(results["unconditional"], False), "false_positive")

    def test_lost_accumulated_edge(self):
        results = evaluate(replace(self.o, history=self.o.fresh, repeated=self.o.fresh))
        self.assertEqual(results["conditioned"], "alarm")
        self.assertEqual(results["unconditional"], "holds")
        self.assertEqual(results["idempotency"], "holds")
        self.assertEqual(results["regression"], "alarm")

    def test_undetermined_is_not_false_positive(self):
        result = evaluate(replace(self.o, contract="undetermined", expected=None))
        self.assertEqual(result["conditioned"], "unsupported")
        self.assertEqual(classify(result["unconditional"], None), "unsupported_alarm")

    def test_inadmissible(self):
        self.assertEqual(set(evaluate(replace(self.o, admissible=False)).values()), {"inconclusive"})

    def test_empty_is_not_missing(self):
        result = evaluate(replace(self.o, contract="replace", fresh=frozenset(), history=frozenset()))
        self.assertEqual(result["conditioned"], "holds")


if __name__ == "__main__":
    unittest.main()
