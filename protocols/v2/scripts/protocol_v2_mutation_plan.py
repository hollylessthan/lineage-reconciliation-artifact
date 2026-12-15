"""E8: GitHub matrix include lists for protocol-v2-mutation.yml.

Prints `datahub=<json>` and `openmetadata=<json>` lines. Every repetition gets an
unmutated `baseline` entry covering the union of the selected mutants' paths.
Usage: python scripts/protocol_v2_mutation_plan.py '"all"|["id", ...]' '[1,2,3]'
"""
import json
import sys
from pathlib import Path

MUTANTS = Path(__file__).resolve().parents[1] / "patches" / "mutants"
CATALOG = {"acryl-datahub": "datahub", "openmetadata-ingestion": "openmetadata"}


def specs():
    return {f.stem: json.loads(f.read_text()) for f in sorted(MUTANTS.glob("*.json"))}


def plan(selected, reps):
    all_specs = specs()
    if selected != "all":
        unknown = sorted(set(selected) - set(all_specs))
        if unknown or not selected:
            raise ValueError(f"unknown or empty mutant selection: {unknown}")
        all_specs = {k: v for k, v in all_specs.items() if k in set(selected)}
    if not reps or len(set(reps)) != len(reps):
        raise ValueError("repetitions must be a nonempty list of distinct labels")
    out = {"datahub": [], "openmetadata": []}
    for catalog in out:
        chosen = {k: v for k, v in all_specs.items() if CATALOG[v["package"]] == catalog}
        if not chosen:
            continue
        union = sorted({p for v in chosen.values() for p in v["paths"]})
        for rep in reps:
            out[catalog].append({"mutant": "baseline", "rep": rep, "paths": " ".join(union)})
            for mid, spec in chosen.items():
                out[catalog].append({"mutant": mid, "rep": rep, "paths": " ".join(spec["paths"])})
    return out


def main():
    selected = sys.argv[1]
    selected = "all" if selected in ("all", '"all"') else json.loads(selected)
    for catalog, rows in plan(selected, json.loads(sys.argv[2])).items():
        print(f"{catalog}={json.dumps(rows)}")


if __name__ == "__main__":
    main()
