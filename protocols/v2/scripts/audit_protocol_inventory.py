"""Independent audit of protocol-v1 evidence inventory and recorded exclusions.

Requires GH_TOKEN and gh CLI. Produces JSON, fails closed on incomplete inventory.
This checks collection integrity, not the correctness of each metamorphic oracle.
"""
import argparse, json, subprocess
from collections import Counter
from pathlib import Path

REPO = "hollylessthan/lineage-reconciliation-study"
def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path], text=True))
def pages(path, key):
    out = []
    for page in range(1, 100):
        rows = api(f"{path}?per_page=100&page={page}")[key]
        out.extend(rows)
        if len(rows) < 100:
            return out
    raise RuntimeError("pagination bound exceeded")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, default=41354467241)
    p.add_argument("--output", type=Path, default=Path("evidence/protocol-v1-inventory-audit.json"))
    args = p.parse_args()
    jobs = pages(f"repos/{REPO}/actions/runs/{args.run}/jobs", "jobs")
    artifacts = pages(f"repos/{REPO}/actions/runs/{args.run}/artifacts", "artifacts")
    counts = Counter(j.get("conclusion") for j in jobs)
    names = [a["name"] for a in artifacts]
    duplicate_names = sorted(n for n, c in Counter(names).items() if c > 1)
    bad = [j["name"] for j in jobs if j.get("conclusion") not in ("success", "failure")]
    expired = [a["name"] for a in artifacts if a.get("expired")]
    # Inventory-level invariants: three repetitions and expected excluded SQL Server route.
    failed = [j["name"] for j in jobs if j.get("conclusion") == "failure"]
    expected_failure = (len(failed) == 6 and
        sum("dh, mssql" in n for n in failed) == 3 and
        sum("datahub-old" in n for n in failed) == 3)
    markers = {f"p1-rep{i}": sum(f"p1-rep{i}" in n for n in names) for i in (1,2,3)}
    outcome = {
        "run_id": args.run, "jobs": len(jobs), "job_conclusions": dict(counts),
        "job_failures": failed, "artifacts": len(artifacts), "artifacts_by_rep": markers,
        "duplicate_artifact_names": duplicate_names, "expired_artifacts": expired,
        "unexpected_job_states": bad, "expected_failure_category_only": expected_failure,
        "expected_exclusions": ["DataHub SQL Server view path", "DataHub 1.5.0 OpenLineage UPSERT path"],
        "limitation": "Inventory check only; compare structured per-path JSON to protocol results separately."
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(outcome, indent=2) + "\n")
    print(json.dumps(outcome, indent=2))
    if bad or expired or duplicate_names or not expected_failure or any(v == 0 for v in markers.values()):
        raise SystemExit("Evidence inventory audit FAILED")
if __name__ == "__main__":
    main()
