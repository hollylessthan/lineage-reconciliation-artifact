"""Independent structured-artifact verification for frozen protocol-v1.

Run: GH_TOKEN=... python scripts/verify_protocol_artifacts.py
Uses gh run download (read-only). No workflow is triggered.
"""
import argparse
import json
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

RUN = 41354467241
EXPECTED = {"dh-view-mssql", "dh-ol [DataHub 1.5.0]"}
def shell(*args):
    subprocess.run(args, check=True)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=int, default=RUN)
    p.add_argument("--directory", type=Path)
    p.add_argument("--output", type=Path, default=Path("results/audit/structured-verification.json"))
    args = p.parse_args()
    tmp = tempfile.TemporaryDirectory() if args.directory is None else None
    root = Path(tmp.name) if tmp else args.directory
    if tmp:
        shell("gh", "run", "download", str(args.run), "--repo",
              "hollylessthan/lineage-reconciliation-study", "--dir", str(root))
    results = list(root.rglob("metamorphic-results.json"))
    issues = []
    grouped = defaultdict(list)
    for path in results:
        obj = json.loads(path.read_text())
        label = obj.get("path", "<unknown>")
        if "datahub-v1.5.0" in str(path):
            label += " [DataHub 1.5.0]"
        elif "openmetadata-1.13.6" in str(path):
            label += " [OpenMetadata 1.13.6]"
        elif "olpatch-v1.5.0" in str(path):
            label += " [v1.5.0]"
        elif "olpatch-v1.8.0" in str(path):
            label += " [v1.8.0]"
        rep = next((i for i in (1,2,3) if f"p1-rep{i}" in str(path)), None)
        if rep is None: issues.append(f"Missing repetition tag: {path}")
        cal = obj.get("calibration")
        histories = obj.get("histories", [])
        relations = obj.get("relations", [])
        good = bool(cal and cal.get("false_alarms") == 0 and relations and histories)
        good &= all(h.get("stable") and "error" not in h for h in histories)
        good &= all(r.get("verdict") not in ("not_testable", "control_failed") for r in relations)
        # Fresh state oracle is independently recomputed from one-step history snapshots.
        expected = {"r0": {("a","out"),("b","out")},
                    "r1": {("a","out"),("c","out")}, "empty": set()}
        exempt = ("inputs_in_start", "inputs_omitted_complete", "inputs_in_complete", "start_only")
        for h in histories:
            hs = h.get("history", [])
            if len(hs) != 1 or "edges" not in h or hs[0].endswith(exempt):
                continue
            parts = hs[0].split(":")
            if len(parts) > 1 and parts[1] in expected:
                observed = set(map(tuple,h["edges"]))
                if observed != expected[parts[1]]: good = False
        grouped[label].append({"rep":rep, "admissible":bool(good),
                               "sha":obj.get("github_sha"),
                               "verdicts":{r["relation"]:r["verdict"] for r in relations},
                               "file":str(path)})
    for name,reps in grouped.items():
        admissible = [r for r in reps if r["admissible"]]
        if len(reps)!=3: issues.append(f"{name}: expected 3 result files, found {len(reps)}")
        if len(admissible) not in (0,3): issues.append(f"{name}: partial admissibility")
        if len(admissible)==3:
            first=admissible[0]["verdicts"]
            if any(r["verdicts"]!=first for r in admissible[1:]):
                issues.append(f"{name}: verdict disagreement between repetitions")
    if not results: issues.append("No structured results found")
    shas = sorted({r["sha"] for reps in grouped.values() for r in reps})
    if len(shas)!=1: issues.append("Results do not share exactly one frozen commit SHA")
    report = {"run":args.run,"results_files":len(results),"path_labels":len(grouped),
              "admissible_3of3":sorted(k for k,v in grouped.items() if len(v)==3 and all(r["admissible"] for r in v)),
              "inadmissible_0of3":sorted(k for k,v in grouped.items() if len(v)==3 and not any(r["admissible"] for r in v)),
              "commit_shas":shas,"issues":issues,
              "limitation":"Companion jobs/real-revision outputs require separate reconciliation; version labels inferred from artifact directory."}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    if issues: raise SystemExit("Structured audit discrepancies detected")
if __name__=="__main__":
    main()
