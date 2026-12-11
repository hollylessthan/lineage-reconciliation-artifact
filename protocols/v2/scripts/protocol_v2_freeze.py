"""Protocol v2 freeze: hash every input that can change a reported result.

  python scripts/protocol_v2_freeze.py write    # writes docs/protocol-v2-freeze.json
  python scripts/protocol_v2_freeze.py verify   # fails if any frozen input changed

Reported workflows run `verify` before executing. Any edit to a frozen file after
the freeze makes reported runs refuse to start until a new, documented freeze.
The freeze file itself and documentation are not hashed.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FREEZE = ROOT / "docs" / "protocol-v2-freeze.json"
INCLUDE = ["scripts", "tests", "fixtures", "patches", "environments", ".github/workflows", ".github/actions"]
TOP = ["requirements*.txt", "compose*.yml", "ci-opensearch-settings.json"]


def files():
    out = set()
    for d in INCLUDE:
        out |= {p for p in (ROOT / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    for pattern in TOP:
        out |= set(ROOT.glob(pattern))
    return sorted(out)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot():
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in files()}
    matrix = subprocess.run([sys.executable, str(ROOT / "scripts" / "protocol_v2_matrix.py"), "--manifest"],
                            capture_output=True, text=True, check=True).stdout
    combined = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return {"protocol_hash": combined, "case_manifest_sha256": hashlib.sha256(matrix.encode()).hexdigest(),
            "file_count": len(hashes), "files": hashes}


def verify(frozen):
    now = snapshot()
    changed = sorted(k for k in set(frozen["files"]) | set(now["files"])
                     if frozen["files"].get(k) != now["files"].get(k))
    if changed or now["case_manifest_sha256"] != frozen["case_manifest_sha256"]:
        raise SystemExit("protocol v2 inputs changed since freeze: " + ", ".join(changed[:20])
                         + (" (case manifest)" if now["case_manifest_sha256"] != frozen["case_manifest_sha256"] else ""))
    return frozen["protocol_hash"]


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if mode == "write":
        snap = snapshot()
        FREEZE.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"protocol_hash": snap["protocol_hash"], "files": snap["file_count"]}))
    elif mode == "verify":
        if not FREEZE.exists():
            raise SystemExit("no protocol v2 freeze recorded")
        print(json.dumps({"protocol_v2_frozen": True, "protocol_hash": verify(json.loads(FREEZE.read_text()))}))
    else:
        raise SystemExit("usage: protocol_v2_freeze.py write|verify")


if __name__ == "__main__":
    main()
