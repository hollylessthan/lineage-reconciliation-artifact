"""Regression checks for the bounded static revision selector.

Synthetic history is intentionally independent of the three public samples.
"""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "screen_revisions.py"
spec = importlib.util.spec_from_file_location("screen_revisions", MODULE)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


class TestRevisionScreen(unittest.TestCase):
    def test_add_remove_modify_and_no_false_positives(self):
        with tempfile.TemporaryDirectory() as dirname:
            repo = Path(dirname)
            git(repo, "init", "-q")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "user.name", "Test")
            git(repo, "commit", "--allow-empty", "-qm", "root baseline")
            (repo / "models").mkdir()
            path = repo / "models" / "output.sql"
            path.write_text("select * from {{ ref('a') }}\n")
            git(repo, "add", ".")
            git(repo, "commit", "-qm", "add model")
            path.write_text("select * from {{ ref('b') }}\n")
            git(repo, "commit", "-qam", "change dependency")
            path.unlink()
            git(repo, "commit", "-qam", "remove model")
            result = mod.screen("example/repo", repo, 10, 10)
            kinds = [x["change_kind"] for x in result["candidates"]]
            self.assertEqual(kinds, ["deleted", "modified", "added"])
            self.assertEqual(result["candidates"][0]["after_refs"], [])
            self.assertEqual(result["candidates"][2]["before_refs"], [])

    def test_comment_not_counted_and_literal_source(self):
        self.assertEqual(mod.references("{# {{ ref('ignored') }} #}\nselect 1"), set())
        self.assertEqual(mod.references("{{ source('raw', 'orders') }}"),
                         {("source", "raw", "orders", "")})


if __name__ == "__main__":
    unittest.main()
