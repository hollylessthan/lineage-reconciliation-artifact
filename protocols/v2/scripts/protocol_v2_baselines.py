"""Offline E4/E8 scoring over common table-level, single-writer observations.

Inputs are actual observations and externally specified expectations. This
module never fabricates observed outcomes or claims native catalog coverage.
"""
from dataclasses import dataclass
from typing import Optional, FrozenSet, Tuple

EdgeSet = FrozenSet[Tuple[str, str]]


@dataclass(frozen=True)
class Observation:
    contract: str
    previous: Optional[EdgeSet]
    fresh: Optional[EdgeSet]
    history: Optional[EdgeSet]
    repeated: Optional[EdgeSet]
    comparable_catalog: Optional[EdgeSet]
    expected: Optional[EdgeSet]
    admissible: bool = True


def equality(a, b):
    if a is None or b is None:
        return "inconclusive"
    return "holds" if a == b else "alarm"


def evaluate(o: Observation):
    names = ("conditioned", "unconditional", "idempotency", "differential", "regression")
    if not o.admissible:
        return dict.fromkeys(names, "inconclusive")
    if o.contract == "replace":
        conditioned = equality(o.history, o.fresh)
    elif o.contract == "additive":
        conditioned = ("inconclusive" if any(x is None for x in (o.previous, o.fresh, o.history))
                       else equality(o.history, o.previous | o.fresh))
    elif o.contract == "undetermined":
        conditioned = "unsupported"
    else:
        raise ValueError("unknown contract")
    return {"conditioned": conditioned,
            "unconditional": equality(o.history, o.fresh),
            "idempotency": equality(o.history, o.repeated),
            "differential": equality(o.history, o.comparable_catalog),
            "regression": equality(o.history, o.expected)}


def classify(verdict, fault):
    """Fault is True, False (valid control), or None (unknown ground truth)."""
    if verdict in {"unsupported", "inconclusive"}:
        return verdict
    if verdict not in {"alarm", "holds"}:
        raise ValueError("unknown verdict")
    if fault is None:
        return "unsupported_alarm" if verdict == "alarm" else "unclassified"
    if fault:
        return "detected" if verdict == "alarm" else "missed"
    return "false_positive" if verdict == "alarm" else "true_negative"
