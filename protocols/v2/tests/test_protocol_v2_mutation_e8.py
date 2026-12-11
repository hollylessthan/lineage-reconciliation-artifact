import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import protocol_v2_mutation_plan as mp  # noqa: E402
import protocol_v2_mutation_report as mr  # noqa: E402

SPECS = {"m1": {"fault_class": "retain_withdrawn", "paths": ["p"]},
         "c0": {"fault_class": "valid_control", "paths": ["p"]}}


def write(root, mutant, rep, verdicts, admissible=True, failures=()):
    d = Path(root) / f"e8-datahub-{mutant}-rep{rep}" / "p"
    d.mkdir(parents=True)
    (d / "metamorphic-results.json").write_text(json.dumps({
        "path": "p", "admissible": admissible, "integrity_failures": list(failures),
        "relations": [{"relation": k, "verdict": v} for k, v in verdicts.items()]}))


class MutationPlanTests(unittest.TestCase):
    def test_real_specs_plan(self):
        out = mp.plan("all", [1, 2])
        self.assertTrue(out["datahub"] and out["openmetadata"])
        self.assertEqual(sum(r["mutant"] == "baseline" for r in out["datahub"]), 2)
        for spec in mp.specs().values():
            self.assertIn(spec["fault_class"], {"retain_withdrawn", "drop_expected", "unexpected_extra",
                                                "valid_control"})
            self.assertTrue(spec["paths"])

    def test_unknown_mutant(self):
        with self.assertRaises(ValueError):
            mp.plan(["nope"], [1])


class MutationReportTests(unittest.TestCase):
    def test_channels(self):
        with tempfile.TemporaryDirectory() as t:
            write(t, "baseline", 1, {"MR1a": "holds", "MR1b": "violation"})
            write(t, "m1", 1, {"MR1a": "violation", "MR1b": "violation"})
            write(t, "c0", 1, {"MR1a": "holds", "MR1b": "violation"})
            rows, issues = mr.compare(mr.load(t), SPECS)
            self.assertEqual(issues, [])
            got = {r["mutant"]: r["outcome"] for r in rows}
            self.assertEqual(got, {"m1": "detected", "c0": "true_negative"})

    def test_gate_channel_and_missing_baseline(self):
        with tempfile.TemporaryDirectory() as t:
            write(t, "baseline", 1, {"MR1a": "holds"})
            write(t, "m1", 1, {"MR1a": "holds"}, admissible=False, failures=["fresh-state oracle mismatch"])
            write(t, "m1", 2, {"MR1a": "holds"})
            rows, issues = mr.compare(mr.load(t), SPECS)
            r1 = next(r for r in rows if r["rep"] == 1)
            self.assertEqual((r1["outcome"], r1["relations"]), ("detected", []))
            self.assertTrue(r1["gate"])
            self.assertTrue(any("no baseline" in i for i in issues))

    def test_missing_mutant_job_is_an_issue(self):
        specs = {"m1": dict(SPECS["m1"], package="acryl-datahub"), "c0": dict(SPECS["c0"], package="acryl-datahub")}
        with tempfile.TemporaryDirectory() as t:
            write(t, "baseline", 1, {"MR1a": "holds"})
            write(t, "m1", 1, {"MR1a": "violation"})
            rows, issues = mr.compare(mr.load(t), specs, reps=[1])
        self.assertTrue(any(i.startswith("c0 rep1: no result") for i in issues))

    def test_relation_missing_in_one_run_is_not_a_kill(self):
        with tempfile.TemporaryDirectory() as t:
            write(t, "baseline", 1, {"MR1a": "holds", "MR1b": "violation"})
            write(t, "c0", 1, {"MR1a": "holds"})
            rows, issues = mr.compare(mr.load(t), SPECS)
        self.assertEqual(rows[0]["outcome"], "true_negative")
        self.assertTrue(any("relations present in one run only ['MR1b']" in i for i in issues))


if __name__ == "__main__":
    unittest.main()
