import sys
import unittest
from pathlib import Path
from copy import deepcopy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_pair import compare, FIELDS


class PairTests(unittest.TestCase):
    def fixture(self):
        a = {k: "same" for k in FIELDS}
        a.update(catalog="datahub", contract="replace", admissible=True,
                 observations={"history": {"final": {"edges": [["a", "out"]]}}})
        b = deepcopy(a)
        b["catalog"] = "openmetadata"
        return a, b

    def test_difference_not_attribution(self):
        a, b = self.fixture()
        b["observations"]["history"]["final"]["edges"] = []
        self.assertEqual(compare(a, b)["verdict"], "alarm")
        self.assertEqual(compare(a, b)["datahub_only"], [("a", "out")])

    def test_unmatched_rejected(self):
        a, b = self.fixture()
        b["size"] = 500
        with self.assertRaises(ValueError):
            compare(a, b)

    def test_inadmissible(self):
        a, b = self.fixture()
        b["admissible"] = False
        self.assertEqual(compare(a, b)["verdict"], "inconclusive")


if __name__ == "__main__":
    unittest.main()
