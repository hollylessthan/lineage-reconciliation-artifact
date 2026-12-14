"""Verify historical freeze hashes, dispatch chronology and reported execution costs."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence/v2"
ledger = json.loads((E / "execution-ledger.json").read_text())
runs = {r["id"]: r for r in ledger["runs"]}
seen = set()
seconds = 0
counts = Counter()
for r in runs.values():
    p = (ROOT / "protocols/v2/docs/protocol-v2-freeze.json"
         if r["head_sha"].startswith("970cc019") else
         E / "freeze-history" / (r["head_sha"][:8] + ".json"))
    manifest = json.loads(p.read_text())
    assert manifest["protocol_hash"] == r["protocol_hash"]
    assert len(manifest["files"]) == manifest["file_count"]
    assert hashlib.sha256(json.dumps(manifest["files"], sort_keys=True).encode()).hexdigest() == r["protocol_hash"]
    assert r["configuration_committed_at"] < r["created_at"]
for j in ledger["jobs"]:
    run = runs[j["run_id"]]
    key = tuple(j[k] for k in ("run_id", "name", "started_at", "completed_at", "conclusion"))
    reason = ("development" if not run["reported"] else
              "not_executed" if not j["started_at"] or not j["completed_at"] or j["conclusion"] == "skipped" else
              "same_execution_as_earlier_attempt" if key in seen else "included")
    assert reason == j["inclusion"], j
    if reason != "included":
        continue
    seen.add(key)
    assert any(s["conclusion"] == "success" for s in j["freeze_steps"]), j
    counts[j["conclusion"]] += 1
    seconds += (datetime.fromisoformat(j["completed_at"]) - datetime.fromisoformat(j["started_at"])).total_seconds()
assert len(seen) == 138 and counts == {"success": 130, "failure": 8}
assert seconds == 90636
print(f"{len(seen)} distinct executed jobs; {seconds / 60:.2f} job-minutes; {dict(counts)}")
