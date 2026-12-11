"""Candidate matched-lifecycle E11 histories; not enabled in the frozen v1 suite."""
import metamorphic_core as core


def matched_relations():
    return [
        core.Relation("MR9d", core.OPENLINEAGE,
                      (core.ol("r1", "inputs_in_start"),),
                      (core.ol("r1", "matched_inputs_in_complete"),),
                      "eq", frozenset({core.REPLACE, core.ADDITIVE, core.UNDETERMINED}),
                      note="matched START and COMPLETE, input distribution only"),
        core.Relation("MR9e", core.OPENLINEAGE,
                      (core.ol("r1", "inputs_omitted_complete"),),
                      (core.ol("r1", "inputs_in_start"),),
                      "eq", frozenset(), kind="characterization",
                      note="matched lifecycle, omitted versus explicit empty completion inputs"),
    ]
