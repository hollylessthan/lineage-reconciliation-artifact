import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import protocol_v2_freeze as fz  # noqa: E402


class FreezeTests(unittest.TestCase):
    def test_snapshot_covers_inputs(self):
        snap = fz.snapshot()
        names = set(snap["files"])
        for required in ("scripts/metamorphic_native.py", "environments/image-lock.json",
                         ".github/workflows/protocol-v2-fixes.yml", "patches/upstream/manifest.json"):
            self.assertIn(required, names)
        self.assertNotIn("docs/protocol-v2-freeze.json", names)

    def test_verify_detects_change(self):
        snap = fz.snapshot()
        tampered = json.loads(json.dumps(snap))
        key = next(iter(tampered["files"]))
        tampered["files"][key] = "0" * 64
        with self.assertRaises(SystemExit):
            fz.verify(tampered)
        self.assertEqual(fz.verify(snap), snap["protocol_hash"])


if __name__ == "__main__":
    unittest.main()
