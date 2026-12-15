"""Candidate native PostgreSQL catalog graph experiment (E3/E4/E10).

Uses real PostgreSQL view DDL and native DataHub/OpenMetadata connectors. The
expected graph is authored independently of the reader. No seeded connector
faults are implemented here. Only disposable loopback services are accepted.
"""
import argparse
import hashlib
import os
import importlib.metadata
import json
import re
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import metamorphic_native as mn
from protocol_v2_graph import fixture, update, impact, ingest_timeout
from protocol_v2_baselines import Observation, evaluate


def graph_sql(nodes, edges, view_nodes):
    """Render an acyclic graph in supplied topological order.

    A fixed set of view identities is preserved even when a dependency set
    becomes empty. SQL reads one column from each declared upstream.
    """
    if len(nodes) != len(set(nodes)) or not all(re.fullmatch(r"n\d+", n) for n in nodes):
        raise ValueError("invalid node identities")
    positions = {n: i for i, n in enumerate(nodes)}
    if not set(view_nodes) <= set(nodes):
        raise ValueError("unknown view identity")
    parents = {n: [] for n in nodes}
    for u, v in edges:
        if u not in positions or v not in positions or positions[u] >= positions[v] or v not in view_nodes:
            raise ValueError("invalid DAG edge")
        parents[v].append(u)
    statements = []
    for n in nodes:
        if n not in view_nodes:
            statements.append(f"create table {{schema}}.{n} (id integer)")
        else:
            query = " union all ".join(f"select id from {{schema}}.{u}" for u in sorted(parents[n]))
            statements.append(f"create or replace view {{schema}}.{n} as " + (query or "select 42::integer as id"))
    return statements


class GraphDDL:
    def setup(self, ns, graph):
        if not re.fullmatch(r"v2[0-9a-f]{12}_(fresh|history|calibration)", ns):
            raise ValueError("invalid disposable schema")
        with mn.pg_conn() as conn, conn.cursor() as cur:
            cur.execute("select 1 from pg_namespace where nspname=%s", (ns,))
            if cur.fetchone():
                raise RuntimeError("database namespace already exists")
            cur.execute(f"create schema {ns}")
            for sql in graph_sql(self.nodes, graph, self.view_nodes):
                cur.execute(sql.format(schema=ns))

    def revise(self, ns, target, upstreams):
        if target not in self.view_nodes or not set(upstreams) <= set(self.nodes):
            raise ValueError("invalid revision")
        sql = " union all ".join(f"select id from {ns}.{u}" for u in sorted(upstreams))
        with mn.pg_conn() as conn, conn.cursor() as cur:
            cur.execute(f"create or replace view {ns}.{target} as " + (sql or "select 42::integer as id"))

    def observe(self, ns, directory, timeout, interval):
        started = time.monotonic()
        state, stable = mn.stable(lambda: self.read(ns), directory, seconds=timeout, interval=interval)
        return {"edges": sorted(state), "stable": stable, "read_seconds": time.monotonic() - started}


class NativeGraph(GraphDDL, mn.DataHubBase):
    def __init__(self, server, out, nodes, view_nodes, incremental):
        super().__init__(server, out, {})
        self.nodes, self.view_nodes, self.incremental = nodes, view_nodes, incremental

    def urns(self, ns):
        from datahub.emitter.mce_builder import make_dataset_urn
        return {n: make_dataset_urn("postgres", f"fixture.{ns}.{n}", "DEV") for n in self.nodes}

    def setup(self, ns, graph):
        if any(self.graph.exists(u) for u in self.urns(ns).values()):
            raise RuntimeError("catalog namespace already exists")
        super().setup(ns, graph)

    def ingest_graph(self, ns, directory):
        self.ingest({"pipeline_name": f"v2-{ns}", "source": {"type": "postgres", "config": {
            "host_port": "127.0.0.1:5432", "database": "fixture", "username": "pilot", "password": "pilot",
            "env": "DEV", "schema_pattern": {"allow": [f"^{ns}$"]}, "include_view_lineage": True,
            "include_view_column_lineage": False, "incremental_lineage": self.incremental,
            "profiling": {"enabled": False}, "stateful_ingestion": {"enabled": False}}},
            "sink": {"type": "datahub-rest", "config": {"server": self.server, "mode": "SYNC"}}}, directory)

    def read(self, ns):
        return self.upstreams(self.urns(ns))

class OMNativeGraph(GraphDDL, mn.OMView):
    """Reuse the existing metadata and postgres-lineage recipes for arbitrary DAGs."""
    service = "v2pg"

    def __init__(self, server, out, nodes, view_nodes, incremental):
        if incremental:
            raise ValueError("OpenMetadata additive view semantics not established for this runner")
        super().__init__(server, out, {})
        self.nodes, self.view_nodes = nodes, view_nodes

    def ingest_graph(self, ns, directory):
        self.ingest(self.recipe("postgres", self.service, {
            "type": "DatabaseMetadata", "markDeletedTables": False, "includeTables": True,
            "includeViews": True, "schemaFilterPattern": {"includes": [f"^{ns}$"]}}, self.conn()),
            directory / "metadata")
        if ns not in self.ents:
            self.ents[ns] = {n: self.api("GET", f"/tables/name/{self.service}.fixture.{ns}.{n}")
                             for n in self.nodes}
            mn.save(directory / "registered-entities.json", self.ents[ns])
        self.ingest(self.recipe("postgres-lineage", self.service, {
            "type": "DatabaseLineage", "processViewLineage": True, "processQueryLineage": False,
            "processStoredProcedureLineage": False, "incrementalLineageProcessing": False,
            "overrideViewLineage": True, "schemaFilterPattern": {"includes": [f"^{ns}$"]}}, self.conn()),
            directory / "lineage")


def edges(record):
    return frozenset(tuple(e) for e in record["edges"]) if record["stable"] else None


def run_case(args):
    f = fixture(args.size, args.shape)
    view_nodes = frozenset(v for _, v in f.initial)
    parents = sorted(u for u, v in f.initial if v == f.target)
    if args.revision == "partial":
        if len(parents) < 2:
            raise ValueError("partial withdrawal requires two or more initial parents")
        remaining = parents[1:]
    else:
        remaining = []
    physical_final = update(f.initial, f.target, remaining, "replace")
    expected = update(f.initial, f.target, remaining, args.contract)
    args.output.mkdir(parents=True, exist_ok=False)
    cls = {"datahub": NativeGraph, "openmetadata": OMNativeGraph}[args.catalog]
    adapter = cls(args.server, args.output, f.nodes, view_nodes, args.contract == "additive")
    adapter.ingest_timeout = ingest_timeout(args.size)
    prefix = "v2" + uuid.uuid4().hex[:12]
    observations = {}
    # Fresh histories are independent; repeated ingestion stays in the history arm.
    for arm, initial in (("fresh", physical_final), ("history", f.initial), ("calibration", physical_final)):
        ns = prefix + "_" + arm
        directory = args.output / arm
        adapter.setup(ns, initial)
        adapter.ingest_graph(ns, directory / "initial")
        observations[arm] = {"ns": ns, "initial": adapter.observe(ns, directory / "read_initial", args.timeout, args.interval)}
        if arm == "history":
            adapter.revise(ns, f.target, remaining)
            adapter.ingest_graph(ns, directory / "revision")
            observations[arm]["final"] = adapter.observe(ns, directory / "read_final", args.timeout, args.interval)
            adapter.ingest_graph(ns, directory / "repeat")
            observations[arm]["repeated"] = adapter.observe(ns, directory / "read_repeat", args.timeout, args.interval)
        mn.save(args.output / "observations.json", observations)
    fresh = edges(observations["fresh"]["initial"])
    previous = edges(observations["history"]["initial"])
    final = edges(observations["history"]["final"])
    repeated = edges(observations["history"]["repeated"])
    calibration = edges(observations["calibration"]["initial"])
    # Check all known fresh states; never use the expected final result as a gate.
    # A stale final state is the subject of the experiment, not an exclusion.
    admissible = (fresh == physical_final and previous == f.initial and calibration == fresh
                  and final is not None and repeated is not None)
    scores = evaluate(Observation(args.contract, previous, fresh, final, repeated,
                                  None, expected, admissible))
    downstream = {n: impact(expected, final, n) for n in f.nodes} if admissible else None
    package = 'acryl-datahub' if args.catalog == 'datahub' else 'openmetadata-ingestion'
    report = {"status": "development-candidate", "catalog": args.catalog,
              "github_sha": os.environ.get('GITHUB_SHA'), "connector_version": importlib.metadata.version(package),
              "case_id": getattr(args, 'case_id', None),
              "size": args.size, "shape": args.shape,
              "revision": args.revision, "contract": args.contract, "target": f.target,
              "initial_graph": sorted(f.initial), "terminal_declaration_graph": sorted(physical_final),
              "expected": sorted(expected), "admissible": admissible, "scores": scores,
              "derived_reachability": downstream, "observations": observations,
              "polling": {"timeout": args.timeout, "interval": args.interval},
              "ingest_timeout_seconds": adapter.ingest_timeout}
    mn.save(args.output / "case-report.json", report)
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--case-id')
    p.add_argument("--catalog", choices=("datahub", "openmetadata"), default="datahub")
    p.add_argument("--server", required=True)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--size", required=True, type=int, choices=(4, 20, 100, 500))
    p.add_argument("--shape", required=True, choices=("chain", "fanout", "diamond"))
    p.add_argument("--contract", required=True, choices=("replace", "additive"))
    p.add_argument("--revision", choices=("partial", "empty"), default="empty")
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument("--interval", type=float, default=2)
    args = p.parse_args()
    url = urlparse(args.server)
    if url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1"):
        p.error("disposable loopback catalog required")
    if args.timeout <= 0 or args.interval <= 0:
        p.error("positive timing parameters required")
    if args.catalog == "openmetadata" and args.contract != "replace":
        p.error("OpenMetadata runner supports only the documented override path")
    result = run_case(args)
    print(json.dumps({"admissible": result["admissible"], "scores": result["scores"]}))
    if not result["admissible"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
