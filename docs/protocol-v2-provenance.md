# Extended evaluation configuration provenance

The reported runs use versioned experimental configurations and digest-pinned container images. The final frozen implementation is under `protocols/v2/`; its manifest covers 136 inputs and the generated case manifest. The [reproduction guide](protocol-v2-reproduction.md) maps the experiment configurations and source identifiers to their observation archives and verification commands.

## Configuration and analysis scope

The four documented configuration changes on 8 December 2026 establish the following reproducibility boundaries:

- **Analysis coverage:** Patch and mutation comparators require complete path, pair and relation coverage. These checks were added before the first batch outputs were examined, without changing its measurement code.
- **Mutation verdict extraction:** Gate verdicts are reconstructed from the harness observation markers (MMHIST, MMREL, MMCAL, MMORACLE) and cross-checked against stderr. This corrected six detections previously misclassified because of interleaved logs; raw observations and patch results were unchanged.
- **Graph ingestion timeout:** The ingestion cap is 300 s for graphs of up to 100 nodes and 4 s per node above 100 (2,000 s at 500 nodes). Two attempts of the first DataHub 500-node repetition terminated without an observation; its separate rerun (48242274079) supplies the admissible result. Polling, admissibility and oracle definitions were unchanged.
- **Sequential multi-writer configuration:** The OpenMetadata 2.1.1 configuration adds a native view-lineage writer, an API writer and a fresh-state integrity control without altering the existing measurement code. P22 was refined after a development run and before the three reported repetitions (48242314891); the initial prediction about overlapping edge ownership did not hold in development.

Predictions P10–P22 were specified before their respective reported repetitions, including those informed by development runs. Overlapping writer histories are characterizations against a study-defined union reference, not defect verdicts. Development runs are excluded from the reported observations and [execution costs](extended-evaluation-cost.md).

The final protocol hash is `f7f05313aaf6948815539c9ac4298d5c67985bc2272814ca4726671177b37a9a`. Earlier measurements use their corresponding preceding frozen implementations, as documented in the [reproduction guide](protocol-v2-reproduction.md).

## Historical records and run verification

[Original prediction and configuration excerpts](protocol-v2-records.md) preserve the dated source statements, including both P22 versions. [Historical freeze manifests](../evidence/v2/freeze-history/) preserve the original hash lists before the final freeze. The final original manifest is [here](../protocols/v2/docs/protocol-v2-freeze.json).

The [execution ledger](../evidence/v2/execution-ledger.json) contains source commit IDs and UTC timestamps, workflow start timestamps and per-job freeze-check outcomes. All 138 distinct reported executions passed their freeze checks. The excluded P22 development job skipped that check. The legacy `development-only` field in graph execution receipts is a static label emitted by `protocol_v2_matrix.py`, not the workflow dispatch status: the workflow invokes the separate freeze verification before reported graph/event jobs. The ledger verifies that check completed successfully on those runs. Historical manifests record source hashes, but superseded implementation bytes are not all distributed.
