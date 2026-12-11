"""E8: kill matrix from downloaded mutation artifacts.

  gh run download RUN_ID -D /tmp/e8
  python scripts/protocol_v2_mutation_report.py /tmp/e8

Artifacts are named e8-<catalog>-<mutant>-rep<N>. A mutant run is compared with
the baseline run of the same catalog and repetition, path by path.

Detection channels, reported separately:
  relations  a relation verdict differs from baseline (metamorphic detection)
  gate       the mutant run fails the integrity gate that baseline passed
             (fresh-state oracle, calibration or stability; regression-style detection)
A mutant is killed in a repetition if any channel fires on any of its paths. A valid
control that fires is a false alarm. Seeded mutants are never upstream defects.

Coverage is checked against the selected mutants and repetitions: a mutant or
baseline that produced no result, a missing path, or a relation present in only one
of the paired runs is an issue (non-zero exit), never a silent omission or a kill.
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

NAME = re.compile(r"^e8-(datahub|openmetadata)-(.+)-rep(\d+)$")
MUTANTS = Path(__file__).resolve().parents[1] / "patches" / "mutants"


def load(root):
    runs = {}
    for f in sorted(Path(root).glob("*/*/metamorphic-results.json")):
        m = NAME.match(f.parent.parent.name)
        if not m:
            raise ValueError(f"unexpected artifact name: {f.parent.parent.name}")
        data = json.loads(f.read_text())
        key = (m.group(1), m.group(2), int(m.group(3)), data["path"])
        if key in runs:
            raise ValueError(f"duplicate result: {key}")
        runs[key] = data
    return runs


def compare(runs, specs, reps=None, mutants=None):
    rows, issues = [], []
    if reps is not None:
        catalogs = {"acryl-datahub": "datahub", "openmetadata-ingestion": "openmetadata"}
        for mid in sorted(mutants if mutants is not None else specs):
            spec = specs[mid]
            cat = catalogs[spec["package"]] if "package" in spec else None
            for rep in reps:
                have = {k[3] for k in runs if k[1] == mid and k[2] == rep and (cat is None or k[0] == cat)}
                if not have:
                    issues.append(f"{mid} rep{rep}: no result (job missing or produced nothing)")
                base = {k[3] for k in runs if k[1] == "baseline" and k[2] == rep and (cat is None or k[0] == cat)}
                for path in sorted(set(spec["paths"]) - base):
                    issues.append(f"baseline rep{rep} {path}: missing (needed by {mid})")
    grouped = defaultdict(dict)
    for (catalog, mutant, rep, path), data in runs.items():
        if mutant != "baseline":
            grouped[catalog, mutant, rep][path] = data
    for (catalog, mutant, rep), paths in sorted(grouped.items()):
        spec = specs.get(mutant)
        if spec is None:
            issues.append(f"{mutant}: no spec")
            continue
        missing = sorted(set(spec["paths"]) - set(paths))
        if missing:
            issues.append(f"{catalog} {mutant} rep{rep}: missing paths {missing}")
        channels = defaultdict(list)
        for path, data in sorted(paths.items()):
            base = runs.get((catalog, "baseline", rep, path))
            if base is None:
                issues.append(f"{catalog} {mutant} rep{rep} {path}: no baseline")
                continue
            if not base.get("admissible"):
                issues.append(f"{catalog} rep{rep} {path}: baseline inadmissible (pair diagnostic only)")
                continue
            if not data.get("admissible"):
                channels["gate"].append(f"{path}: {'; '.join(data.get('integrity_failures', []))}")
            b = {r["relation"]: r["verdict"] for r in base["relations"]}
            m = {r["relation"]: r["verdict"] for r in data["relations"]}
            one_sided = sorted(set(b) ^ set(m))
            if one_sided:
                issues.append(f"{catalog} {mutant} rep{rep} {path}: relations present in one run only {one_sided}")
            for rel in sorted(set(b) & set(m)):
                if b.get(rel) != m.get(rel):
                    channels["relations"].append(f"{path} {rel}: {b.get(rel)} -> {m.get(rel)}")
        control = spec["fault_class"] == "valid_control"
        killed = bool(channels)
        rows.append({"catalog": catalog, "mutant": mutant, "rep": rep, "fault_class": spec["fault_class"],
                     "origin": spec.get("origin"), "expected_channel": spec.get("expected_channel"),
                     "killed": killed, "relations": channels.get("relations", []), "gate": channels.get("gate", []),
                     "outcome": ("false_alarm" if killed else "true_negative") if control
                     else ("detected" if killed else "missed")})
    return rows, issues


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--reps", default="1,2,3", help="repetitions the dispatch requested")
    p.add_argument("--mutants", default="all", help='comma-separated mutant IDs, or "all"')
    a = p.parse_args()
    specs = {f.stem: json.loads(f.read_text()) for f in MUTANTS.glob("*.json")}
    selected = None if a.mutants == "all" else a.mutants.split(",")
    rows, issues = compare(load(a.root), specs, [int(r) for r in a.reps.split(",")], selected)
    print("| Catalog | Mutant | Rep | Fault class | Outcome | Relations channel | Gate channel |")
    print("|---|---|---:|---|---|---|---|")
    for r in rows:
        print(f"| {r['catalog']} | {r['mutant']} | {r['rep']} | {r['fault_class']} | {r['outcome']} | "
              f"{'; '.join(r['relations']) or '-'} | {'; '.join(r['gate']) or '-'} |")
    for i in issues:
        print(i)
    if issues or not rows:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
