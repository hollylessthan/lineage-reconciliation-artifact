"""Synthetic regression tests for the protocol-v1 post-hoc retention analyzer.

Run: python -m unittest discover -s tests -p test_r1_retention_check.py
No network or catalog access.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from r1_retention_check import audit


def record(tag, path, **kwargs):
    return tag + " " + json.dumps({"path": path, **kwargs})


def fixture():
    jobs = []
    for path, variants in (
        ("dh-ol-patch", ("patch-old", "patch-new")),
        ("dh-view-incremental", ("view",)),
        ("om-dbt-default", ("dbt",)),
        ("om-ol", ("ol-old", "ol-new")),
        ("dh-dbt", ("dbt-old", "dbt-new")),
    ):
        for variant in variants:
            for rep in (1, 2, 3):
                history = {
                    ("r0",): ("a", "b"),
                    ("r1",): ("a", "c"),
                    ("r0", "r1"): ("a", "b", "c"),
                }
                if path not in ("dh-ol-patch", "om-ol"):
                    history.update({("empty",): (), ("r0", "empty"): ("a", "b")})
                lines = [
                    record("MMCAL", path, false_alarms=0),
                    record("MMREL", path, rel="MR4a", verdict="holds"),
                ]
                for h, edges in history.items():
                    lines.append(record("MMHIST", path, history=["rev:" + x for x in h],
                                        stable=True, edges=[[x, "out"] for x in edges]))
                jobs.append(({"name": f"core-rep{rep} / {variant}", "id": len(jobs) + 1,
                              "status": "completed", "conclusion": "success"},
                             rep, "\n".join(lines)))
    return jobs


class RetentionAuditTests(unittest.TestCase):
    def test_complete_fixture(self):
        rows = audit(fixture(), "synthetic")
        self.assertEqual(len(rows), 30)
        original = [r for r in rows if r["assignment"] == "original"]
        revised = [r for r in rows if r["assignment"] == "revised"]
        self.assertEqual((len(original), len(revised)), (24, 6))
        self.assertTrue(all(r["retains_r0"] for r in original))
        self.assertTrue(all(r["retains_r0"] is None and r["pair"] == "MR1b" for r in revised))
        self.assertTrue(all(r["unconditioned"] == "alarm" for r in rows))
        self.assertTrue(all(len(s["log_sha256"]) == 64 for r in rows for s in r["source"]))

    def test_missing_repetition(self):
        with self.assertRaises(ValueError):
            audit(fixture()[1:], "synthetic")

    def test_missing_history(self):
        jobs = fixture()
        job, rep, log = jobs[0]
        jobs[0] = job, rep, "\n".join(log.splitlines()[:-1])
        with self.assertRaises(ValueError):
            audit(jobs, "synthetic")

    def test_conflicting_duplicate(self):
        jobs = fixture()
        job, rep, log = jobs[0]
        extra = record("MMHIST", "dh-ol-patch", history=["rev:r0"],
                       stable=True, edges=[["c", "out"]])
        jobs[0] = job, rep, log + "\n" + extra
        with self.assertRaises(ValueError):
            audit(jobs, "synthetic")

    def test_failed_job(self):
        jobs = fixture()
        jobs[0][0]["conclusion"] = "failure"
        with self.assertRaises(ValueError):
            audit(jobs, "synthetic")

    def test_failed_job_explained_by_other_inadmissible_path(self):
        jobs = fixture()
        job, rep, log = jobs[0]
        job["conclusion"] = "failure"
        jobs[0] = job, rep, log + "\n" + record("MMCAL", "dh-ol", false_alarms=1)
        self.assertEqual(len(audit(jobs, "synthetic")), 30)

    def test_inadmissible_calibration(self):
        jobs = fixture()
        job, rep, log = jobs[0]
        jobs[0] = job, rep, log.replace('"false_alarms": 0', '"false_alarms": 1')
        with self.assertRaises(ValueError):
            audit(jobs, "synthetic")

    def test_missing_configuration(self):
        with self.assertRaises(ValueError):
            audit(fixture()[3:], "synthetic")


if __name__ == "__main__":
    unittest.main()
