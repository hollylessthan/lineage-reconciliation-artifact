"""E6: apply vendored upstream fix diffs to an installed connector package.

Each diff in patches/upstream/manifest.json is pinned to an upstream commit, a
package version and the SHA-256 of every touched file before and after the
patch. The tool refuses to run if the installed version or any pristine hash
differs, applies the diff with `patch`, checks the patched hashes, byte-compiles
the files, and confirms that Python imports each patched module from the same
location. It writes a receipt that the workflow archives with the results.

  python scripts/protocol_v2_patch.py apply  --receipt results/patch-receipt.json DIFF [DIFF ...]
  python scripts/protocol_v2_patch.py verify --receipt results/patch-receipt.json   # before each run

A patched build tests the proposed change; it does not by itself establish the
intended contract or upstream acceptance (see the manifest status field).
"""
import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'patches' / 'upstream' / 'manifest.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def site_root(package):
    return Path(importlib.metadata.distribution(package).locate_file('')).resolve()


def imported_from(relative):
    """Where Python would load the file from, without executing package __init__ code.

    Submodules resolve under the top-level package's search path, so the file
    is imported from that package directory joined with the remaining path.
    """
    parts = Path(relative).parts
    spec = importlib.util.find_spec(parts[0])
    if spec is None or not spec.submodule_search_locations:
        return None
    locations = [Path(x).resolve() for x in spec.submodule_search_locations]
    if len(locations) != 1:
        return None  # namespace package split across directories: ambiguous
    return locations[0].joinpath(*parts[1:]).resolve()


def check_files(entry, root, key):
    bad = {}
    for rel, hashes in entry['files'].items():
        path = root / rel
        actual = sha(path) if path.is_file() else None
        if actual != hashes[key]:
            bad[rel] = actual
    return bad


def apply(names, manifest=None, run=subprocess.run):
    manifest = manifest or json.loads(MANIFEST.read_text())
    receipt = []
    for name in names:
        if name not in manifest:
            raise ValueError(f'unknown patch: {name}')
        entry = manifest[name]
        diff = MANIFEST.parent / name
        if sha(diff) != entry['diff_sha256']:
            raise ValueError(f'diff hash mismatch: {name}')
        version = importlib.metadata.version(entry['package'])
        if version != entry['version']:
            raise ValueError(f"{entry['package']} {version} installed; {name} requires {entry['version']}")
        root = site_root(entry['package'])
        bad = check_files(entry, root, 'pristine_sha256')
        if bad:
            raise ValueError(f'pristine hash mismatch for {name}: {sorted(bad)}')
        cmd = ['patch', f"-p{entry['strip']}", '--forward', '--batch', '--no-backup-if-mismatch',
               '-d', str(root), '-i', str(diff)]
        dry = run(cmd + ['--dry-run'], capture_output=True, text=True)
        if dry.returncode:
            raise RuntimeError(f'patch dry run failed for {name}: {dry.stdout[-500:]}')
        done = run(cmd, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f'patch failed for {name}: {done.stdout[-500:]}')
        bad = check_files(entry, root, 'patched_sha256')
        if bad:
            raise ValueError(f'patched hash mismatch for {name}: {sorted(bad)}')
        for rel in entry['files']:
            py_compile.compile(str(root / rel), doraise=True)
        receipt.append(record(name, entry, root))
    return receipt


def record(name, entry, root):
    origins = {rel: str(imported_from(rel)) for rel in entry['files']}
    for rel, origin in origins.items():
        if origin != str((root / rel).resolve()):
            raise RuntimeError(f'{rel} imports from {origin}, not the patched file')
    return {'patch': name, 'package': entry['package'], 'version': entry['version'],
            'source': entry['source'], 'diff_sha256': entry['diff_sha256'], 'site_root': str(root),
            'files': {rel: entry['files'][rel]['patched_sha256'] for rel in entry['files']},
            'import_origins': origins}


def verify(receipt, manifest=None):
    """Deployment-time assertion: the patched files are still the ones imported."""
    manifest = manifest or json.loads(MANIFEST.read_text())
    for item in receipt:
        entry = manifest[item['patch']]
        root = site_root(entry['package'])
        if importlib.metadata.version(entry['package']) != entry['version']:
            raise ValueError(f"package version changed for {item['patch']}")
        bad = check_files(entry, root, 'patched_sha256')
        if bad:
            raise ValueError(f"patched files changed for {item['patch']}: {sorted(bad)}")
        record(item['patch'], entry, root)
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=('apply', 'verify'))
    p.add_argument('patches', nargs='*')
    p.add_argument('--receipt', type=Path, required=True)
    # intermixed: `apply --receipt R a.diff b.diff` must keep the diffs after the option
    a = p.parse_intermixed_args()
    if a.mode == 'apply':
        if not a.patches:
            p.error('name at least one patch')
        if a.receipt.exists():
            p.error('receipt already exists')
        receipt = apply(a.patches)
        a.receipt.parent.mkdir(parents=True, exist_ok=True)
        a.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
    else:
        verify(json.loads(a.receipt.read_text()))
    print(json.dumps({'mode': a.mode, 'ok': True}))


if __name__ == '__main__':
    sys.exit(main())
