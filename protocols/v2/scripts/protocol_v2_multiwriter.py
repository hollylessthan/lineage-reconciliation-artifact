"""E3 multi-writer: two lineage writers on one OpenMetadata asset (protocol v2, amendment 4).

Writer W1 is native PostgreSQL view lineage (source ViewLineage, overrideViewLineage=true, run on
the patched connector so that a view's withdrawal is applied). Writer W2 is a second tool writing
through the lineage API (source Manual). Both write upstream edges into the same view `out`.

Each history runs twice in disjoint namespaces:
  fresh    only the final assertions of W1 and W2 are written once (integrity gate)
  history  the steps are applied in order
The expected store under source-scoped replacement is the union of each writer's last assertion.
A history is admissible when the fresh arm equals that union, the history's initial union is
observed, and every read is stable. Overlap histories (both writers assert the same edge) are
characterizations: OpenMetadata keeps one relationship, and one recorded source, per edge.

  python scripts/protocol_v2_multiwriter.py --server http://127.0.0.1:8585 --output results/multiwriter
"""
import argparse
import json
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse

import metamorphic_native as mn

VIEW = "ViewLineage"
API = "Manual"

# Each step: ("w1", inputs) re-ingests the view reading `inputs`; ("w2", inputs) makes W2 assert
# exactly `inputs` (delete-by-source Manual, then one PUT per edge; empty means withdraw).
HISTORIES = {
    "mw1-disjoint-partial": {"steps": [("w1", "ab"), ("w2", "c"), ("w1", "a")], "kind": "defect-capable"},
    "mw2-disjoint-empty": {"steps": [("w1", "a"), ("w2", "c"), ("w1", "")], "kind": "defect-capable"},
    "mw3-api-withdraws": {"steps": [("w1", "a"), ("w2", "c"), ("w2", "")], "kind": "defect-capable"},
    "mw4-overlap-view-last": {"steps": [("w1", "a"), ("w2", "a"), ("w1", "a"), ("w1", "")],
                              "kind": "characterization"},
    "mw5-overlap-api-last": {"steps": [("w1", "a"), ("w2", "a"), ("w1", "")], "kind": "characterization"},
    "mw6-overlap-api-withdraws": {"steps": [("w1", "a"), ("w2", "a"), ("w2", "")], "kind": "characterization"},
    "mw7-overlap-api-withdraws-view-reruns": {"steps": [("w1", "a"), ("w2", "a"), ("w2", ""), ("w1", "a")],
                                              "kind": "characterization"},
}


def assertions(steps):
    """Each writer's last assertion after `steps` (W1 starts from its first ingestion)."""
    last = {}
    for writer, inputs in steps:
        last[writer] = frozenset(inputs)
    return last


def expected_union(steps):
    return frozenset(x for s in assertions(steps).values() for x in s)


def initial_steps(steps):
    """The prefix up to and including the first assertion of each writer."""
    seen, out = set(), []
    for step in steps:
        out.append(step)
        seen.add(step[0])
        if seen == {"w1", "w2"}:
            return out
    raise ValueError("history must involve both writers")


def view_sql(ns, inputs):
    return " union all ".join(f"select id from {ns}.{x}" for x in sorted(inputs)) or "select 42::integer as id"


class MultiWriter(mn.OMView):
    def write_view(self, ns, inputs, d):
        with mn.pg_conn() as conn, conn.cursor() as c:
            c.execute(f"create or replace view {ns}.out as " + view_sql(ns, inputs))
        self.ingest(self.recipe("postgres", self.service, {
            "type": "DatabaseMetadata", "markDeletedTables": False, "includeTables": True, "includeViews": True,
            "schemaFilterPattern": {"includes": [f"^{ns}$"]}}, self.conn()), d / "metadata")
        if ns not in self.ents:
            self.ents[ns] = {n: self.api("GET", f"/tables/name/{self.service}.fixture.{ns}.{n}") for n in mn.NAMES}
            mn.save(d / "registered-entities.json", self.ents[ns])
        self.ingest(self.recipe("postgres-lineage", self.service, {
            "type": "DatabaseLineage", "processViewLineage": True, "processQueryLineage": False,
            "processStoredProcedureLineage": False, "incrementalLineageProcessing": False,
            "overrideViewLineage": True, "schemaFilterPattern": {"includes": [f"^{ns}$"]}}, self.conn()),
            d / "lineage")

    def write_api(self, ns, inputs, d):
        ents = self.ents[ns]
        self.api("DELETE", f"/lineage/table/{ents['out']['id']}/type/{API}", ok404=True)
        for x in sorted(inputs):
            self.api("PUT", "/lineage", {"edge": {
                "fromEntity": {"id": ents[x]["id"], "type": "table"},
                "toEntity": {"id": ents["out"]["id"], "type": "table"},
                "lineageDetails": {"source": API}}})
        mn.save(d / "api-write.json", {"asserted": sorted(inputs), "source": API})

    def read_sources(self, ns):
        """Upstream edges into `out` from the store, each with the source OpenMetadata recorded."""
        ents = self.ents[ns]
        ids = {e["id"]: n for n, e in ents.items()}
        lin = self.api("GET", f"/lineage/table/{ents['out']['id']}?upstreamDepth=1&downstreamDepth=0")
        found = set()
        for edge in lin.get("upstreamEdges") or []:
            if edge["toEntity"] != ents["out"]["id"]:
                continue
            if edge["fromEntity"] not in ids:
                raise RuntimeError("Unknown lineage endpoint")
            found.add((ids[edge["fromEntity"]], (edge.get("lineageDetails") or {}).get("source")))
        return frozenset(found), lin.get("upstreamEdges")

    def observe(self, ns, d, timeout, interval):
        state, ok = mn.stable(lambda: self.read_sources(ns), d, seconds=timeout, interval=interval)
        return {"edges": sorted(state), "stable": ok}

    def step(self, ns, writer, inputs, d):
        if ns not in self.ents and writer == "w2":
            raise RuntimeError("W1 must register the view first")
        (self.write_view if writer == "w1" else self.write_api)(ns, inputs, d)


def run_history(adapter, name, spec, prefix, out, timeout, interval):
    steps = spec["steps"]
    final = assertions(steps)
    rec = {"history": name, "kind": spec["kind"], "steps": steps,
           "expected_union": sorted(expected_union(steps)),
           "final_assertions": {w: sorted(s) for w, s in final.items()}}
    # Fresh arm: W1's final view, then W2's final assertion; no prior state.
    ns = f"{prefix}_{name.split('-')[0]}_f"
    mn.pg_schema(ns)
    adapter.step(ns, "w1", "".join(sorted(final["w1"])), out / name / "fresh" / "w1")
    adapter.step(ns, "w2", "".join(sorted(final["w2"])), out / name / "fresh" / "w2")
    rec["fresh"] = adapter.observe(ns, out / name / "fresh" / "read", timeout, interval)
    # History arm.
    ns = f"{prefix}_{name.split('-')[0]}_h"
    mn.pg_schema(ns)
    init = initial_steps(steps)
    reads = []
    for i, (writer, inputs) in enumerate(steps):
        adapter.step(ns, writer, inputs, out / name / "history" / f"{i:02d}-{writer}")
        if i == len(init) - 1 or i == len(steps) - 1:
            reads.append({"after_step": i, **adapter.observe(ns, out / name / "history" / f"read-{i:02d}",
                                                             timeout, interval)})
    rec["history_reads"] = reads
    fresh_nodes = frozenset(x for x, _ in map(tuple, rec["fresh"]["edges"]))
    init_nodes = frozenset(x for x, _ in map(tuple, reads[0]["edges"]))
    final_nodes = frozenset(x for x, _ in map(tuple, reads[-1]["edges"]))
    rec["admissible"] = (rec["fresh"]["stable"] and all(r["stable"] for r in reads)
                         and fresh_nodes == expected_union(steps)
                         and init_nodes == expected_union(init))
    rec["final_nodes"] = sorted(final_nodes)
    rec["verdict"] = (None if not rec["admissible"]
                      else "holds" if final_nodes == expected_union(steps) else "violation")
    rec["lost"] = sorted(expected_union(steps) - final_nodes)
    rec["retained"] = sorted(final_nodes - expected_union(steps))
    return rec


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", required=True)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--histories", default="all")
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument("--interval", type=float, default=2)
    a = p.parse_args()
    u = urlparse(a.server)
    if u.scheme != "http" or u.hostname not in ("localhost", "127.0.0.1"):
        p.error("disposable loopback catalog required")
    names = list(HISTORIES) if a.histories == "all" else json.loads(a.histories)
    a.output.mkdir(parents=True, exist_ok=False)
    adapter = MultiWriter(a.server, a.output, {})
    prefix = "mw" + uuid.uuid4().hex[:10]
    results = []
    for name in names:
        rec = run_history(adapter, name, HISTORIES[name], prefix, a.output, a.timeout, a.interval)
        results.append(rec)
        print("MMMW " + json.dumps({k: rec[k] for k in ("history", "kind", "admissible", "verdict",
                                                       "expected_union", "final_nodes", "lost", "retained")}),
              flush=True)
        print("MMMWSRC " + json.dumps({"history": name, "fresh": rec["fresh"]["edges"],
                                       "final": rec["history_reads"][-1]["edges"]}), flush=True)
    mn.save(a.output / "multiwriter-report.json", {"catalog": "openmetadata", "results": results})
    if not all(r["admissible"] for r in results):
        sys.exit("Harness integrity gate failed: inadmissible multi-writer history")


if __name__ == "__main__":
    main()
