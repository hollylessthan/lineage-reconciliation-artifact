import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_mutation import mutate, sha


class MutationTests(unittest.TestCase):
    def test_exact_source_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / "connector.py"
            old, new = b"def emit():\n    return ['a']\n", b"def emit():\n    return []\n"
            file.write_bytes(old)
            spec = {"relative_path": "connector.py", "fault_class": "drop_expected",
                    "before": "return ['a']", "after": "return []",
                    "pristine_sha256": sha(old), "mutated_sha256": sha(new)}
            receipt = mutate(root, spec)
            self.assertEqual(file.read_bytes(), new)
            self.assertEqual(receipt["mutated_sha256"], sha(new))
            with self.assertRaises(ValueError):
                mutate(root, spec)

    def test_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                mutate(Path(tmp), {"relative_path": "../outside.py"})


if __name__ == "__main__":
    unittest.main()
