"""E8 candidate source-level mutation installer.

Applies a reviewed, exact-context source edit to an isolated installed package.
Never chooses a mutation site automatically. Each build must carry the pristine
and mutated hashes, reviewed rationale, and independently specified fault class.
No native mutation is claimed until the installed connector executes it.
"""
import argparse
import hashlib
import json
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def mutate(root, spec):
    root = Path(root).resolve()
    relative = Path(spec["relative_path"])
    path = (root / relative).resolve()
    if relative.is_absolute() or root not in path.parents or path.suffix != ".py":
        raise ValueError("mutation must target a Python file inside isolated package root")
    if spec.get("fault_class") not in {"retain_withdrawn", "retain_one_withdrawn", "drop_expected",
                                       "unexpected_extra", "non_idempotence", "cross_source_delete",
                                       "partial_event_loss", "column_mapping", "valid_control"}:
        raise ValueError("unknown fault class")
    original = path.read_bytes()
    if sha(original) != spec["pristine_sha256"]:
        raise ValueError("pristine source hash mismatch")
    old, new = spec["before"].encode(), spec["after"].encode()
    if not old or old == new or original.count(old) != 1:
        raise ValueError("mutation requires exactly one nontrivial context match")
    changed = original.replace(old, new, 1)
    compile(changed, str(path), "exec")
    if sha(changed) != spec["mutated_sha256"]:
        raise ValueError("mutated source hash mismatch")
    path.write_bytes(changed)
    return {"id": spec.get("id"), "fault_class": spec["fault_class"], "file": str(relative),
            "pristine_sha256": sha(original), "mutated_sha256": sha(changed)}


def mutate_installed(spec):
    """Apply a spec to the installed package it names; check version and import origin."""
    import importlib.metadata
    from protocol_v2_patch import imported_from, site_root
    version = importlib.metadata.version(spec["package"])
    if version != spec["version"]:
        raise ValueError(f"{spec['package']} {version} installed; mutant requires {spec['version']}")
    root = site_root(spec["package"])
    receipt = mutate(root, spec)
    origin = imported_from(spec["relative_path"])
    if origin != (root / spec["relative_path"]).resolve():
        raise RuntimeError(f"{spec['relative_path']} imports from {origin}, not the mutated file")
    receipt.update(package=spec["package"], version=version, site_root=str(root), import_origin=str(origin))
    return receipt


def verify_installed(receipt):
    """Before each run: the mutated file is unchanged and still the imported one."""
    from protocol_v2_patch import imported_from
    path = Path(receipt["site_root"]) / receipt["file"]
    if sha(path.read_bytes()) != receipt["mutated_sha256"]:
        raise ValueError(f"mutated file changed: {path}")
    if imported_from(receipt["file"]) != path.resolve():
        raise RuntimeError(f"{receipt['file']} no longer imported from the mutated file")
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--isolated-package-root", type=Path,
                   help="apply to this directory; omit to apply to the installed package named in the spec")
    p.add_argument("--spec", type=Path)
    p.add_argument("--receipt", required=True, type=Path)
    p.add_argument("--verify", action="store_true", help="re-check an existing receipt before a run")
    args = p.parse_args()
    if args.verify:
        verify_installed(json.loads(args.receipt.read_text()))
        return
    if not args.spec:
        p.error("--spec required")
    if args.receipt.exists():
        p.error("receipt already exists")
    spec = json.loads(args.spec.read_text())
    receipt = (mutate(args.isolated_package_root, spec) if args.isolated_package_root
               else mutate_installed(spec))
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
