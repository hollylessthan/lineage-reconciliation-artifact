"""E12: locate the failing stage of an inadmissible path from its result directory.

  python scripts/protocol_v2_diagnose.py results/dh-view-mssql [results/dh-ol ...]

For every recorded history it inspects, in order:
  ingestion   native ingestion exit code (execution.json) and error lines in ingest.log
  parser      ingestion succeeded but the log reports SQL-parsing/table errors and no lineage was read
  stability   the observation samples never reached three identical reads
  reader      the lineage read raised an error
and reports the first failing stage per history plus the path-level counts. A history
that passes every stage but mismatches the fresh-state oracle is reported as
`oracle_mismatch` with its observed and expected edges. No parser defect is assumed;
unexplained cases are `unexplained` and stay in the denominator.
"""
import argparse
import json
import re
from pathlib import Path

PARSER = re.compile(r"(sql.?pars\w*|table_error|SqlParsingError|Unable to parse|sqlglot)", re.I)
ERROR = re.compile(r"(Traceback|ERROR|Pipeline finished with at least 1 failures)")


def load(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def history_stage(hdir, record):
    logs = sorted(hdir.rglob("ingest.log"))
    executions = [load(e) for e in sorted(hdir.rglob("execution.json"))]
    codes = [e.get("exit_code") for e in executions if isinstance(e, dict) and "exit_code" in e]
    text = "\n".join(p.read_text(errors="replace") for p in logs)
    if record.get("error"):
        if any(c for c in codes):
            return "ingestion", {"exit_codes": codes, "error": record["error"]}
        return "reader", {"error": record["error"]}
    if any(c for c in codes):
        return "ingestion", {"exit_codes": codes, "errors": ERROR.findall(text)[:5]}
    samples = load(hdir / "observations.json") or []
    if record.get("stable") is False:
        seq = [s.get("edges") for s in samples]
        return "stability", {"reads": len(seq), "distinct_states": len({json.dumps(x) for x in seq}),
                             "last_t": samples[-1].get("t") if samples else None}
    if PARSER.search(text) and not record.get("edges"):
        return "parser", {"matches": sorted(set(m.lower() for m in PARSER.findall(text)))[:5]}
    return None, {}


def diagnose(result_dir):
    result_dir = Path(result_dir)
    res = load(result_dir / "metamorphic-results.json")
    if res is None:
        return {"path": result_dir.name, "stage": "harness", "detail": "no metamorphic-results.json"}
    rows, counts = [], {}
    for h in res.get("histories", []):
        stage, detail = history_stage(result_dir / "histories" / h["ns"], h)
        rows.append({"ns": h["ns"], "history": h["history"], "stage": stage or "passed", "detail": detail})
        counts[stage or "passed"] = counts.get(stage or "passed", 0) + 1
    failures = res.get("integrity_failures", [])
    oracle = [f for f in failures if f.startswith("fresh-state oracle mismatch")]
    if oracle and set(counts) <= {"passed"}:
        counts["oracle_mismatch"] = len(oracle)
    explained = set(counts) - {"passed"}
    return {"path": res.get("path"), "admissible": res.get("admissible"), "integrity_failures": failures,
            "stage_counts": counts,
            "verdict": (sorted(explained)[0] if len(explained) == 1 else
                        "multiple:" + ",".join(sorted(explained)) if explained else
                        ("unexplained" if failures else "admissible")),
            "histories": rows}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("dirs", nargs="+", type=Path)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    out = [diagnose(d) for d in a.dirs]
    for d in out:
        print(json.dumps({k: d.get(k) for k in ("path", "admissible", "verdict", "stage_counts")}))
    if a.output:
        a.output.write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
