"""Enumerate and execute explicitly selected development-only protocol-v2 cases.

No default execution. This does not freeze a scientific protocol or certify
container pins. External deployment and approved scope are prerequisites.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def cases():
    rows = []
    def add(id, kind, catalog, requirements, **kwargs):
        rows.append(dict(id=id, kind=kind, catalog=catalog, requirements=requirements, **kwargs))
    for catalog in ("datahub", "openmetadata"):
        for size in (4, 20, 100, 500):
            add(f"graph-{catalog}-chain-{size}", "graph", catalog, ["E3", "E4", "E10"],
                size=size, shape="chain", revision="empty", contract="replace", reps=3)
        for shape, revision in (("fanout", "empty"), ("diamond", "empty"), ("diamond", "partial")):
            add(f"graph-{catalog}-{shape}-{revision}", "graph", catalog, ["E3", "E4", "E10"],
                size=20, shape=shape, revision=revision, contract="replace", reps=3)
    for shape, revision in (("chain", "empty"), ("diamond", "partial")):
        add(f"graph-datahub-additive-{shape}", "graph", "datahub", ["E3", "E4", "E10"],
            size=20, shape=shape, revision=revision, contract="additive", reps=3)
    for path, catalog in (("dh-ol", "datahub"), ("om-ol", "openmetadata"), ("marquez-ol", "marquez")):
        add(f"event-{path}", "event", catalog, ["E2", "E11"], path=path, reps=10)
    assert len({r["id"] for r in rows}) == len(rows)
    return rows


def manifest():
    rows = cases()
    return {"status": "development-only", "cases": rows,
            "candidate_repetitions": sum(r["reps"] for r in rows),
            "not_covered": ["E1 full persistence arms", "E5 verified immutable deployment",
                            "E6/E7 exact patch and current builds", "E8 actual connector mutation",
                            "E9 parse recovery and replay", "E12 historical exclusion diagnostics",
                            "E3 multi-writer/column/cross-platform/concurrency",
                            "E10 independent native consumer-query results"]}


def command(row, server, output, rep, timeout=60, interval=2):
    if not 1 <= rep <= row["reps"]:
        raise ValueError("repetition outside candidate manifest")
    if row["kind"] == "graph":
        return [sys.executable, str(ROOT / "protocol_v2_native_graph.py"),
                "--catalog", row["catalog"], "--server", server,
                "--output", str(output), "--case-id", f"{row['id']}-rep{rep}",
                "--size", str(row["size"]), "--shape", row["shape"],
                "--contract", row["contract"], "--revision", row["revision"],
                "--timeout", str(timeout), "--interval", str(interval)]
    return [sys.executable, str(ROOT / "metamorphic_native.py"), row["path"],
            "--server", server, "--output", str(output), "--suite", "v2-events",
            "--poll-timeout", str(timeout), "--poll-interval", str(interval)]


def plan(selected="all", reps=None):
    """GitHub matrix include lists per catalog: one entry per case repetition.

    Each entry runs on its own runner with a fresh deployment, so repetitions stay
    independent. `selected` is "all" or a list of case IDs; `reps` caps repetitions.
    """
    rows = cases()
    known = {r["id"] for r in rows}
    if selected != "all":
        unknown = sorted(set(selected) - known)
        if unknown or not selected:
            raise ValueError(f"unknown or empty case selection: {unknown}")
        rows = [r for r in rows if r["id"] in set(selected)]
    if reps is not None and reps < 1:
        raise ValueError("reps must be positive")
    out = {"datahub": [], "openmetadata": [], "marquez": []}
    for r in rows:
        for rep in range(1, min(r["reps"], reps or r["reps"]) + 1):
            out[r["catalog"]].append({"case": r["id"], "rep": rep})
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", action="store_true")
    p.add_argument("--plan", help='JSON list of case IDs, or "all"; prints per-catalog matrices')
    p.add_argument("--max-reps", type=int)
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument("--interval", type=float, default=2)
    p.add_argument("--case")
    p.add_argument("--server")
    p.add_argument("--output", type=Path)
    p.add_argument("--rep", type=int, default=1)
    p.add_argument("--execute-development", action="store_true")
    args = p.parse_args()
    if args.manifest:
        print(json.dumps(manifest(), indent=2))
        return
    if args.plan is not None:
        selected = "all" if args.plan == "all" else json.loads(args.plan)
        print(json.dumps(plan(selected, args.max_reps)))
        return
    matches = [r for r in cases() if r["id"] == args.case]
    if len(matches) != 1 or not args.server or not args.output:
        p.error("select one known case, server and output")
    cmd = command(matches[0], args.server, args.output.resolve(), args.rep, args.timeout, args.interval)
    print(json.dumps(cmd))
    if not args.execute_development:
        return
    if args.output.exists():
        p.error("output directory already exists")
    from urllib.parse import urlparse
    parsed = urlparse(args.server)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}:
        p.error("disposable loopback catalog required")
    limit = 3600
    if matches[0]["kind"] == "graph":
        from protocol_v2_graph import case_timeout
        limit = case_timeout(matches[0]["size"], args.timeout)
    code = subprocess.run(cmd, check=False, timeout=limit).returncode
    args.output.mkdir(parents=True, exist_ok=True)
    receipt = {"status": "development-only", "case": matches[0], "rep": args.rep,
               "command": cmd, "exit_code": code, "case_timeout_seconds": limit,
               "manifest_sha256": hashlib.sha256(json.dumps(manifest(), sort_keys=True).encode()).hexdigest()}
    (args.output / "execution-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
