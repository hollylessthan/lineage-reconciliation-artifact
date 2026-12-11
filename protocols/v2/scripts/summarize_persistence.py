"""Aggregate E1 reports with explicit coverage and admissibility checks.

The default is the original nine paths and three repetitions. A different
candidate manifest must be specified explicitly; a smoke run is diagnostic.
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

PATHS = {"dh-dbt", "dh-view", "dh-view-incremental", "dh-ol",
         "om-dbt-override", "om-dbt-default", "om-view", "om-ol", "marquez-ol"}
CLASSES = {"persisted", "changed", "inconclusive", "unobserved"}


def summarize(root, reps=(1, 2, 3), paths=PATHS, labels=("late", "restart")):
    root = Path(root)
    expected = {(p, label, rep) for p in paths for label in labels for rep in reps}
    seen, issues = {}, []
    for file in sorted(root.rglob("persistence-*.json")):
        data = json.loads(file.read_text())
        relative = file.relative_to(root)
        match = re.search(r"-e1-rep(\d+)$", relative.parts[0])
        if not match:
            raise ValueError(f"missing repetition identity: {relative}")
        key = (data["path"], data["label"], int(match.group(1)))
        if key in seen:
            raise ValueError(f"duplicate report: {key}")
        if key not in expected:
            raise ValueError(f"unexpected report: {key}")
        seen[key] = data
        if data.get("not_applicable"):
            continue
        if not data.get("original_admissible"):
            issues.append((key, "initially inadmissible"))
        hist = data["histories"]
        if not hist:
            issues.append((key, "empty histories"))
        counts = Counter(h[data["label"]]["class"] for h in hist)
        if set(counts) - CLASSES or dict(counts) != data["history_classes"]:
            raise ValueError(f"inconsistent history counts: {key}")
        if counts["inconclusive"] or counts["unobserved"]:
            issues.append((key, "unusable histories"))
        for h in hist:
            read = h[data["label"]]
            if data["label"].startswith("late") and read["class"] in {"persisted", "changed"}:
                if read.get("delay_s") is None or read["delay_s"] < data["wait_seconds"]:
                    issues.append((key, "minimum observation delay not met"))
        if not data.get("relations"):
            issues.append((key, "no relations"))
        elif any(r["verdict"] in {"not_testable", "control_failed"} for r in data["relations"]):
            issues.append((key, "unusable relation/control"))
    issues.extend((key, "missing report") for key in sorted(expected - seen.keys()))
    return seen, issues


def report(seen):
    groups = defaultdict(list)
    for (path, label, rep), data in seen.items():
        if data.get("not_applicable"):
            continue
        groups[path, label].append((rep, data))
    lines = ["| Path | Phase | Reps | Initially admissible | Persisted | Changed | Inconclusive | Unobserved | Verdict changes |",
             "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for (path, label), rows in sorted(groups.items()):
        counts = Counter()
        changes = []
        for rep, data in sorted(rows):
            counts.update(data["history_classes"])
            changes.extend(f"rep {rep} {c['relation']}: {c['original']} -> {c[label]}"
                           for c in data["verdict_changes"])
        lines.append(f"| {path} | {label} | {len(rows)} | "
                     f"{sum(bool(d.get('original_admissible')) for _, d in rows)} | "
                     + " | ".join(str(counts[c]) for c in ("persisted", "changed", "inconclusive", "unobserved"))
                     + " | " + ("; ".join(changes) or "none") + " |")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--reps", default="1,2,3")
    p.add_argument("--paths", default=",".join(sorted(PATHS)))
    p.add_argument("--diagnostic", action="store_true")
    p.add_argument("--labels", default="late,restart", help="e.g. late,restart,late-index,restart-index")
    args = p.parse_args()
    reps = tuple(int(x) for x in args.reps.split(","))
    paths = set(args.paths.split(","))
    if not reps or len(set(reps)) != len(reps) or min(reps) < 1 or not paths <= PATHS:
        p.error("invalid expected paths or repetitions")
    labels = tuple(args.labels.split(","))
    if not set(labels) <= {"late", "restart", "late-index", "restart-index"}:
        p.error("unknown label")
    seen, issues = summarize(args.root, reps, paths, labels)
    print(report(seen))
    for key, reason in issues:
        print(f"{key}: {reason}")
    if args.diagnostic:
        print("Development/diagnostic run; not confirmatory evidence.")
    if issues:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
