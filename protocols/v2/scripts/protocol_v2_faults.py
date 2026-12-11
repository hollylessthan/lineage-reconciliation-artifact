"""Independent candidate fault taxonomy for offline controls (E8).

These transformations seed observation-level faults only. They are useful
for scorer unit tests, not evidence of native connector mutant detection.
Native fault injection needs a separate implementation and validity checks.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Seed:
    name: str
    edges: frozenset
    changed: bool


def seeds(previous, expected, target, valid_extra):
    """Generate distinct candidate fault classes; mark equivalent cases."""
    previous, expected = frozenset(previous), frozenset(expected)
    if valid_extra in expected or valid_extra[1] != target:
        raise ValueError("extra-edge control must be absent and target the revised entity")
    withdrawn = sorted(e for e in previous - expected if e[1] == target)
    remaining = sorted(e for e in expected if e[1] == target)
    candidates = {
        "retain_withdrawn": expected | frozenset(withdrawn),
        "retain_one_withdrawn": expected | frozenset(withdrawn[:1]),
        "drop_expected": expected - frozenset(remaining[:1]),
        "unexpected_extra": expected | {valid_extra},
    }
    return [Seed(name, frozenset(graph), graph != expected) for name, graph in candidates.items()]
