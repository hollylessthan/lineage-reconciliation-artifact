"""E4 compare two native graph reports without rerunning or inventing observations."""
import argparse
import json
from pathlib import Path

FIELDS = ("size", "shape", "revision", "contract", "target", "initial_graph",
          "terminal_declaration_graph", "expected", "polling")


def compare(a, b):
    if a.get("catalog") == b.get("catalog") or {a.get("catalog"), b.get("catalog")} != {"datahub", "openmetadata"}:
        raise ValueError("requires DataHub and OpenMetadata reports")
    if any(a.get(k) != b.get(k) for k in FIELDS):
        raise ValueError("unmatched fixtures or observation settings")
    if a.get("contract") != "replace":
        raise ValueError("only the comparable replacement paths are implemented")
    if not a.get("admissible") or not b.get("admissible"):
        return {"verdict": "inconclusive", "reason": "inadmissible peer"}
    left = {tuple(e) for e in a["observations"]["history"]["final"]["edges"]}
    right = {tuple(e) for e in b["observations"]["history"]["final"]["edges"]}
    return {"verdict": "holds" if left == right else "alarm",
            "datahub_only": sorted(left - right if a["catalog"] == "datahub" else right - left),
            "openmetadata_only": sorted(right - left if a["catalog"] == "datahub" else left - right),
            "interpretation": "difference is an alarm, not proof of which catalog is incorrect"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    args = p.parse_args()
    print(json.dumps(compare(json.loads(args.a.read_text()), json.loads(args.b.read_text())), indent=2))


if __name__ == "__main__":
    main()
