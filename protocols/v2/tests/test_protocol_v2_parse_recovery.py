import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import protocol_v2_parse_recovery as pr  # noqa: E402


class ParseRecoveryTests(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(pr.classify("Env var required but not provided: 'DBT_SCHEMA'"), "missing_env_var")
        self.assertEqual(pr.classify("Required var 'start_date' not found in config"), "missing_var")
        self.assertEqual(pr.classify("This version of dbt is not supported with the 'x' package"), "dbt_version")
        self.assertEqual(pr.classify("Compilation Error in model foo"), "compilation_error")
        self.assertEqual(pr.classify(""), "unknown")

    def test_env_and_vars(self):
        files = ["select * from {{ env_var('DBT_SCHEMA') }}", "schema: \"{{ env_var(\"TARGET_DB\", 'x') }}\""]
        self.assertEqual(pr.env_refs(files), ["DBT_SCHEMA", "TARGET_DB"])
        self.assertEqual(pr.missing_vars("Required var 'a' not found ... Required var 'b' not found"), ["a", "b"])

    def test_outcome(self):
        node = lambda deps: {"unique_id": "model.p.m", "database": "d", "schema": "s", "alias": "m",
                             "depends_on_nodes": deps}
        self.assertEqual(pr.outcome(node(["model.p.a"]), node([])), "confirmed_to_zero")
        self.assertEqual(pr.outcome(node(["model.p.a"]), node(["model.p.b"])), "not_confirmed")
        self.assertEqual(pr.outcome(None, node([])), "unrecovered")
        changed = dict(node([]), alias="other")
        self.assertEqual(pr.outcome(node(["model.p.a"]), changed), "identity_changed")


if __name__ == "__main__":
    unittest.main()
