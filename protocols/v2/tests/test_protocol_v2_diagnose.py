import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import protocol_v2_diagnose as dg  # noqa: E402


def make(root, histories, failures, files):
    d = Path(root)
    (d / "metamorphic-results.json").write_text(json.dumps(
        {"path": "dh-view-mssql", "admissible": not failures, "integrity_failures": failures, "histories": histories}))
    for rel, text in files.items():
        f = d / "histories" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return d


class DiagnoseTests(unittest.TestCase):
    def test_parser_stage(self):
        with tempfile.TemporaryDirectory() as t:
            d = make(t, [{"ns": "n1", "history": ["rev:r0"], "edges": [], "stable": True}],
                     ["fresh-state oracle mismatch for rev:r0"],
                     {"n1/step0/ingest.log": "WARNING sql_parsing: table_error Unable to parse view",
                      "n1/step0/execution.json": json.dumps({"exit_code": 0})})
            out = dg.diagnose(d)
            self.assertEqual(out["verdict"], "parser")

    def test_stability_and_ingestion(self):
        with tempfile.TemporaryDirectory() as t:
            d = make(t, [{"ns": "n1", "history": ["ol:r1:full"], "edges": [["a", "out"]], "stable": False},
                         {"ns": "n2", "history": ["ol:r0:full"], "error": "RuntimeError('x')"}],
                     ["history execution failed or did not stabilize"],
                     {"n1/observations.json": json.dumps([{"t": 0, "edges": []}, {"t": 2, "edges": [["a", "out"]]}]),
                      "n2/step0/execution.json": json.dumps({"exit_code": 1})})
            out = dg.diagnose(d)
            self.assertEqual(out["stage_counts"], {"stability": 1, "ingestion": 1})
            self.assertTrue(out["verdict"].startswith("multiple:"))

    def test_unexplained_oracle(self):
        with tempfile.TemporaryDirectory() as t:
            d = make(t, [{"ns": "n1", "history": ["rev:r0"], "edges": [["a", "out"]], "stable": True}],
                     ["fresh-state oracle mismatch for rev:r0"], {})
            self.assertEqual(dg.diagnose(d)["verdict"], "oracle_mismatch")


if __name__ == "__main__":
    unittest.main()
