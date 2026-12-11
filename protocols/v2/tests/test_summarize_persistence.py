import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from summarize_persistence import summarize


class SummaryTests(unittest.TestCase):
    def test_missing_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "metamorphic-datahub-e1-rep1" / "dh-view"
            folder.mkdir(parents=True)
            data = {"path": "dh-view", "label": "late", "original_admissible": True,
                    "wait_seconds": 600, "history_classes": {"persisted": 1},
                    "histories": [{"late": {"class": "persisted", "delay_s": 601}}],
                    "relations": [{"verdict": "holds"}], "verdict_changes": []}
            (folder / "persistence-late.json").write_text(json.dumps(data))
            seen, issues = summarize(root, (1,), {"dh-view"}, ("late",))
            self.assertEqual(len(seen), 1)
            self.assertFalse(issues)
            _, issues = summarize(root, (1, 2), {"dh-view"}, ("late",))
            self.assertEqual(issues[0][1], "missing report")
            (folder / "persistence-late-copy.json").write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                summarize(root, (1,), {"dh-view"}, ("late",))


if __name__ == "__main__":
    unittest.main()
