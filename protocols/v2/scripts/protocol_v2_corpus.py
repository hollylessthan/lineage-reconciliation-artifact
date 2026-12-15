"""E9 corpus provenance and full-denominator exact-history deduplication.

Offline helpers. Exact commit-set equality identifies copied histories, not
all possible forks or rewritten equivalents. Keep exclusions in the ledger.
"""
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, timezone

SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def fingerprint(commits):
    commits = tuple(commits)
    if not commits or not all(SHA.fullmatch(c) for c in commits):
        raise ValueError("missing or invalid immutable commit identities")
    return hashlib.sha256(("\n".join(sorted(set(commits))) + "\n").encode()).hexdigest()


def candidate_manifest(repos, *, query, timestamp=None):
    names = [r["repo"] for r in repos]
    if len(set(names)) != len(names):
        raise ValueError("duplicate repository in candidate list")
    return {"query": query, "retrieved_at": timestamp or datetime.now(timezone.utc).isoformat(),
            "selection": "first distinct non-fork repositories in code-search response order",
            "candidates": [{"rank": i, "repo": name} for i, name in enumerate(names, 1)]}


def deduplicate(rows):
    groups = defaultdict(list)
    excluded = []
    for row in rows:
        if row.get("error") or not row.get("history_fingerprint"):
            excluded.append({"repo": row["repo"], "reason": row.get("error") or "missing history fingerprint"})
        else:
            groups[row["history_fingerprint"]].append(row)
    unique, copies = [], []
    for key, members in sorted(groups.items()):
        # First candidate wins, independent of whether it contains a transition.
        members.sort(key=lambda r: (r["rank"], r["repo"]))
        unique.append(members[0])
        if len(members) > 1:
            copies.append({"history_fingerprint": key, "representative": members[0]["repo"],
                           "members": [m["repo"] for m in members]})
    return {"candidate_count": len(rows), "unique_scanned_count": len(unique),
            "unique_active_count": sum(bool(r.get("active")) for r in unique),
            "unique": unique, "duplicate_groups": copies, "excluded": excluded}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
