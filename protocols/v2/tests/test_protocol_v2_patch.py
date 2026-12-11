import hashlib
import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import protocol_v2_patch as pp  # noqa: E402

ORIGINAL = "def emit(upstreams):\n    if not upstreams:\n        return None\n    return list(upstreams)\n"
FIXED = "def emit(upstreams):\n    return list(upstreams)\n"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class PatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.site = root / 'site'
        pkg = self.site / 'fakepkg'
        pkg.mkdir(parents=True)
        (pkg / '__init__.py').write_text('')
        (pkg / 'lineage.py').write_text(ORIGINAL)
        info = self.site / 'fakepkg-1.0.dist-info'
        info.mkdir()
        (info / 'METADATA').write_text('Metadata-Version: 2.1\nName: fakepkg\nVersion: 1.0\n')
        (info / 'RECORD').write_text('')
        src = root / 'src'
        (src / 'a/pkg/src/fakepkg').mkdir(parents=True)
        (src / 'b/pkg/src/fakepkg').mkdir(parents=True)
        (src / 'a/pkg/src/fakepkg/lineage.py').write_text(ORIGINAL)
        (src / 'b/pkg/src/fakepkg/lineage.py').write_text(FIXED)
        diff = subprocess.run(['diff', '-u', 'a/pkg/src/fakepkg/lineage.py', 'b/pkg/src/fakepkg/lineage.py'],
                              cwd=src, capture_output=True, text=True).stdout
        self.patches = root / 'patches'
        self.patches.mkdir()
        (self.patches / 'fix.diff').write_text(diff)
        self.manifest = {'fix.diff': {
            'package': 'fakepkg', 'version': '1.0', 'strip': 3, 'source': {'commit': 'x'},
            'diff_sha256': hashlib.sha256(diff.encode()).hexdigest(),
            'files': {'fakepkg/lineage.py': {'pristine_sha256': sha(ORIGINAL), 'patched_sha256': sha(FIXED)}}}}
        sys.path.insert(0, str(self.site))
        importlib.invalidate_caches()
        self._manifest_path = pp.MANIFEST
        pp.MANIFEST = self.patches / 'manifest.json'

    def tearDown(self):
        pp.MANIFEST = self._manifest_path
        sys.path.remove(str(self.site))
        sys.modules.pop('fakepkg', None)
        self.tmp.cleanup()

    def test_apply_and_verify(self):
        receipt = pp.apply(['fix.diff'], self.manifest)
        self.assertEqual((self.site / 'fakepkg/lineage.py').read_text(), FIXED)
        self.assertEqual(receipt[0]['files']['fakepkg/lineage.py'], sha(FIXED))
        self.assertTrue(pp.verify(receipt, self.manifest))

    def test_rejects_wrong_pristine(self):
        (self.site / 'fakepkg/lineage.py').write_text(ORIGINAL + '# drift\n')
        with self.assertRaises(ValueError):
            pp.apply(['fix.diff'], self.manifest)

    def test_rejects_tampered_diff(self):
        (self.patches / 'fix.diff').write_text((self.patches / 'fix.diff').read_text() + '\n')
        with self.assertRaises(ValueError):
            pp.apply(['fix.diff'], self.manifest)

    def test_verify_detects_later_change(self):
        receipt = pp.apply(['fix.diff'], self.manifest)
        (self.site / 'fakepkg/lineage.py').write_text(ORIGINAL)
        with self.assertRaises(ValueError):
            pp.verify(receipt, self.manifest)

    def test_cli_accepts_receipt_before_patch_names(self):
        import subprocess as sp
        script = Path(pp.__file__)
        out = sp.run([sys.executable, str(script), "apply", "--receipt", "/nonexistent/dir/r.json", "nope.diff"],
                     capture_output=True, text=True)
        self.assertNotIn("unrecognized arguments", out.stderr)
        self.assertIn("unknown patch", out.stderr)

    def test_real_manifest_is_consistent(self):
        manifest = json.loads(self._manifest_path.read_text())
        for name, entry in manifest.items():
            diff = self._manifest_path.parent / name
            self.assertEqual(hashlib.sha256(diff.read_bytes()).hexdigest(), entry['diff_sha256'], name)
            touched = {'/'.join(l[6:].strip().split('/')[2:]) for l in diff.read_text().splitlines()
                       if l.startswith('+++ b/')}
            self.assertEqual(touched, set(entry['files']), name)


if __name__ == '__main__':
    unittest.main()
