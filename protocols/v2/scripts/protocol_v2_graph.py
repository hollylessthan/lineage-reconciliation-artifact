"""Offline graph fixtures and independent expected-state helpers for protocol v2.

This module does not ingest into a catalog or claim native experimental results.
Edges are directed upstream -> downstream; table-level single-writer scope only.
"""
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import FrozenSet, Tuple

Edge = Tuple[str, str]
Graph = FrozenSet[Edge]


@dataclass(frozen=True)
class Fixture:
    nodes: Tuple[str, ...]
    initial: Graph
    target: str


def fixture(size: int, shape: str) -> Fixture:
    if size < 4:
        raise ValueError("at least four entities required")
    nodes = tuple(f"n{i}" for i in range(size))
    if shape == "chain":
        edges = {(nodes[i], nodes[i + 1]) for i in range(size - 1)}
    elif shape == "fanout":
        edges = {(nodes[0], n) for n in nodes[1:]}
    elif shape == "diamond":
        edges = {(nodes[0], n) for n in nodes[1:-1]}
        edges |= {(n, nodes[-1]) for n in nodes[1:-1]}
    else:
        raise ValueError(f"unsupported shape: {shape}")
    return Fixture(nodes, frozenset(edges), nodes[-1])


def update(graph: Graph, target: str, upstreams, contract: str) -> Graph:
    """Expected graph from an independently specified complete declaration.

    Undetermined operations deliberately have no exact-state oracle.
    """
    incoming = {(u, target) for u in upstreams}
    if contract == "replace":
        return frozenset({e for e in graph if e[1] != target} | incoming)
    if contract == "additive":
        return frozenset(set(graph) | incoming)
    raise ValueError("no exact-state oracle for undetermined contract")


def reachable(graph: Graph, source: str) -> FrozenSet[str]:
    adjacency = defaultdict(set)
    for u, v in graph:
        adjacency[u].add(v)
    visited, pending = {source}, deque([source])
    while pending:
        for v in adjacency[pending.popleft()]:
            if v not in visited:
                visited.add(v)
                pending.append(v)
    return frozenset(visited - {source})


def impact(expected: Graph, observed: Graph, source: str) -> dict:
    want, got = reachable(expected, source), reachable(observed, source)
    tp = len(want & got)
    return {"expected": sorted(want), "observed": sorted(got),
            "false_affected": sorted(got - want), "missed_affected": sorted(want - got),
            "precision": tp / len(got) if got else float(not want),
            "recall": tp / len(want) if want else 1.0}


def compare_exact(expected: Graph, observed: Graph) -> dict:
    return {"equal": expected == observed,
            "missing": sorted(expected - observed), "extra": sorted(observed - expected)}


def ingest_timeout(size):
    """Per-ingestion subprocess cap in seconds for a native graph case (amendment 3).

    The connector work grows with the number of catalogued entities, so the cap
    grows with graph size: 300 s for graphs up to 100 nodes (unchanged), and
    4 s per node beyond that (2000 s at 500 nodes). The cap bounds runaway jobs;
    it is not a measurement threshold and does not affect any verdict.
    """
    if size < 1:
        raise ValueError("size must be positive")
    return 300 if size <= 100 else 4 * size


def case_timeout(size, poll_timeout):
    """Outer wall-clock cap for one graph case: five ingestions and five reads, plus margin."""
    return max(3600, int(5 * ingest_timeout(size) + 5 * poll_timeout + 600))
