"""Read-only audit using raw aspects and an independent closure computation."""
import json
from pathlib import Path
import sys


def reachability(edges, names):
    # Fixed point over all ordered pairs, independent of the collector's DFS.
    pairs = set(edges)
    while True:
        expanded = pairs | {(a, c) for a, b in pairs for b2, c in pairs if b == b2}
        if expanded == pairs:
            return expanded
        pairs = expanded


def verify(root):
    traces = json.loads((root / "live-results.json").read_text())
    if len(traces) != 6 or len({t["case"] for t in traces}) != 6:
        raise ValueError("Expected six distinct trace families")
    names = ("a", "b", "c", "out")
    gold = json.loads((Path(__file__).parents[1] / "fixtures/expected.json").read_text())
    changed_revision = {"replacement": "r1", "last_dependency_removed": "empty",
                        "explicit_missing_manifest": "r0", "unreported_omission": "r1",
                        "stale_artifact_replay": "r1", "interrupted_delivery": "r0"}
    observations = 0
    for trace in traces:
        env = trace["environment"]
        endpoints = {f"urn:li:dataset:(urn:li:dataPlatform:{p},fixture.main.{n},{env})": n
                     for p in ("dbt", "duckdb") for n in names}
        folder = root / "live" / trace["mode"] / trace["case"]
        for path in folder.glob("*/observations.json"):
            samples = json.loads(path.read_text())
            for sample in samples:
                derived = set()
                if len(sample["aspects"]) != 4:
                    raise ValueError("Incomplete model observation")
                for target, data in sample["aspects"].items():
                    if data["status"]["removed"]:
                        raise ValueError("Removed model was counted as active")
                    for u in (data["upstreamLineage"] or {}).get("upstreams", []):
                        derived.add((endpoints[u["dataset"]], endpoints[target]))
                if derived != {tuple(e) for e in sample["edges"]}:
                    raise ValueError("Raw aspects disagree with recorded edges")
                observations += 1
        for phase in ("changed", "recovery"):
            result = trace[phase]
            revision = (changed_revision[trace["case"]] if phase == "changed" else
                        "empty" if trace["case"] == "last_dependency_removed" else "r1")
            wanted = {tuple(e) for e in gold[revision]}
            observed = {tuple(e) for e in result["observed_edges"]}
            if ({tuple(e) for e in result["missing"]} != wanted - observed or
                    {tuple(e) for e in result["extra"]} != observed - wanted or
                    result["exact"] != (observed == wanted)):
                raise ValueError("Score disagrees with independently selected fixture truth")
            samples = json.loads((folder / phase / "observations.json").read_text())
            if samples[-1]["edges"] != result["observed_edges"]:
                raise ValueError("Summary differs from final observation")
            pairs = reachability({tuple(e) for e in result["observed_edges"]}, names)
            wanted_pairs = reachability(wanted, names)
            for q in result["queries"]:
                answer = sorted(b if q["direction"] == "downstream" else a
                                for a, b in pairs
                                if (a if q["direction"] == "downstream" else b) == q["root"])
                if answer != q["observed"]:
                    raise ValueError("Query result disagrees with independent closure")
                gold_answer = sorted(b if q["direction"] == "downstream" else a
                                     for a, b in wanted_pairs
                                     if (a if q["direction"] == "downstream" else b) == q["root"])
                if gold_answer != q["expected"]:
                    raise ValueError("Query oracle disagrees with fixture truth")
            if result["query_matches"] != sum(q["observed"] == q["expected"] for q in result["queries"]):
                raise ValueError("Incorrect query match count")
    cut = json.loads((root / "live/default/interrupted_delivery/changed/interruption.json").read_text())
    if not cut["target_blocked"] or cut["child_return_code"] != -9:
        raise ValueError("Unverified interruption")
    if not any(200 <= w["status"] < 300 for w in cut["forwarded_writes"]):
        raise ValueError("No acknowledged writes before interruption")
    return {"traces": len(traces), "raw_observations_verified": observations,
            "interruption_verified": True, "independent_query_audit": "passed"}


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
