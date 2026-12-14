# Historical prediction and configuration records

The following are **verbatim excerpts from committed records**, exported for the public artifact. Unrelated planning text is omitted and one historical cross-reference is rendered as plain filenames; the prediction statements are unchanged, not newly composed commitments. Each excerpt identifies the source commit, its UTC commit timestamp, original path, original Git blob SHA-1 and line range. The source commits are identifiers of the original experiment repository, not publicly resolvable commits. These exports and the corresponding GitHub Actions metadata support the chronology; they are not a third-party timestamp certification. The preserved final implementation alone cannot reconstruct every superseded source file.

## Prediction statements

### P10–P13: persistence

Source: `docs/protocol-v2-e1.md`, commit `3160d3e05a48f8362f3eb325c1b4f1b58d603124` (2026-12-09T00:25:48Z), blob `c82ab2720de235dd58c51d71eaf72ee2c66f6a97`, lines 33–40.

## Predictions (committed before running)

| ID | Prediction | Basis |
|---|---|---|
| P10 | MR1b differences remain under `late` and `restart` on `dh-dbt`, `dh-view`, `om-dbt-override` and `om-view` (R1, R2, R3); R3 is a characterization | The empty replacement is never sent to the server (R1, R3) or never triggers a deletion (R2), suggesting that withdrawal will not occur during the observed interval |
| P11 | MR9a and MR9c remain violations on `dh-ol` UPSERT (R4) | The empty `DataJobInputOutput` aspect is written synchronously |
| P12 | No relation that held in protocol-v1 changes verdict on any path | Holding relations depend on stored aspects or rows that are already written |
| P13 | No history is inconclusive on the batch paths; OpenLineage paths may show isolated inconclusive reads after restart while the search index warms | DataHub OpenLineage job lookup goes through search |

### P14–P17: patch validation

Source: `docs/protocol-v2-fixes.md`, commit `3160d3e05a48f8362f3eb325c1b4f1b58d603124` (2026-12-09T00:25:48Z), blob `6eb5d06bf6e590659a7c09a481da3649c6fcf8bd`, lines 31–38.

## Predictions

| ID | Prediction |
|---|---|
| P14 | OpenMetadata 2.1.1 `pre`: MR1b is violated on om-dbt-override and om-view, as on 2.0.7 |
| P15 | OpenMetadata `post`: MR1b holds on both patched paths; every other relation, and every control path, keeps its `pre` verdict |
| P16 | DataHub `post`: MR1b holds on dh-view and dh-dbt; no other verdict changes except P17 |
| P17 | On the patched dbt paths (dh-dbt, om-dbt-override), MR7 may change from holds to differs. MR7 compares an omitted dependency key with an explicit empty declaration, and once the explicit empty declaration withdraws edges the two can legitimately differ. Added after the development smoke run (runs 48178049202, 48180270079) showed this change in both catalogs; it is entailed by the fix, not a regression |

### P18–P21: additional expectations

Source: `docs/protocol-v2-freeze.md`, commit `3160d3e05a48f8362f3eb325c1b4f1b58d603124` (2026-12-09T00:25:48Z), blob `9126aa2aa76c5aa15cc1bc88cff58b2f754860b0`, lines 22–31.

## Predictions added at freeze

These are recorded before any reported run. P10–P17 are in `protocol-v2-e1.md` and `protocol-v2-fixes.md`.

| ID | Prediction | Basis |
|---|---|---|
| P18 | OpenMetadata's search-backed lineage (`late-index`, `restart-index`) still shows edges the lineage store removed, on ⟨r0,r1⟩ for om-dbt-override and on ⟨r0, clear⟩ for om-dbt-override, om-dbt-default and om-view, in all three repetitions. The store layer persists unchanged. | Development smoke 48182927308 (1 rep). If it replicates, it is a candidate index-consistency defect. It is reported only after confirming that the endpoint is meant to reflect deletions |
| P19 | DataHub 1.5.0 UPSERT is admissible in all three repetitions at both 60 s and 300 s polling, with MR9a/MR9c violated (R4). The SQL Server view path is inadmissible at the parser stage in all three | Smoke 48182939686 |
| P20 | dh-m1 and om-m1 are detected through relations (MR1a, MR1c). dh-m2 and dh-m3 are detected only by the fresh-state integrity gate. Both controls cause no change | Smoke 48182932666. dh-m1 was restricted to dh-view before freeze because it is equivalent on dh-dbt |
| P21 | Every graph case reproduces the replacement-path final-dependency alarm (conditioned, unconditional and regression oracles) and idempotency holds. Differential stays inconclusive for single-catalog cases | Smoke 48178054790, 48182951563 |

### P22: original development expectation

Source: `docs/protocol-v2-freeze.md`, commit `e22d1a03563db78c7435b2712ac18165d8df33f4` (2026-12-09T06:03:02Z), blob `1d4fe1a04c390dfb178f7a38db7e875131f2f0bf`, lines 108–113.

**P22 (before any run):**

- mw1–mw3 hold. Each writer's replacement removes only its own edges, because the connector deletes lineage by source before re-adding.
- mw5 holds.
- **mw4 loses edge `a`.** OpenMetadata stores one relationship per edge, and the most recent write sets its source (`LineageRepository.addLineage`). After W1 rewrites `a` it is attributed to `ViewLineage` alone, so W1's withdrawal deletes it even though W2 still asserts it.
- The overlap histories characterize single-attribution provenance. OpenMetadata does not document a multi-writer contract, so they are not defect claims.

### P22: expectation evaluated in the three reported repetitions

Source: `docs/protocol-v2-freeze.md`, commit `970cc0194abee4401c4dea9a75f61c39641b05ee` (2026-12-09T06:14:57Z), blob `3a583195f9c4b880dc05ad5b03e2defc3234e10f`, lines 110–119.

**P22.** First recorded before any run. Revised after the one development run (48240689258, never reported) and before any reported run. The revision follows the cause found in the connector code.

- mw1–mw3 hold. Each writer's replacement removes only its own edges, because the connector deletes lineage by source before re-adding.
- **The development run refuted the original mw4 prediction** (that the view writer's rewrite re-attributes the edge to `ViewLineage`). Edge `a` kept the source `Manual` and survived.
- **Cause:** when an edge already exists, the connector sends a PATCH (`add_lineage(check_patch=True)`). That PATCH never changes the recorded source, while an API PUT replaces it. OpenMetadata keeps one relationship, and one source, per edge.
- **Revised predictions:**
  - mw4 and mw5 hold, because the edge stays attributed to `Manual`.
  - **mw6 loses edge `a`.** W2's delete-by-source removes the edge, although W1 still declares it.
  - **mw7 holds.** The view writer's next run re-adds the edge.
- The overlap histories characterize single-source attribution. OpenMetadata does not document a multi-writer contract, so they are not defect claims. mw6 shows that, under overlap, a withdrawal by one writer can remove another writer's edge until that writer runs again.

## Material configuration records

### Analysis coverage

Source: `docs/protocol-v2-freeze.md`, commit `93c96c551bfdd97c8a8163c12c61451a1b79973b` (2026-12-09T02:08:21Z), blob `d30acd8c9a6ad444ae024ff8e78da5eba45aa3e7`, lines 54–60.

- `protocol_v2_fix_compare.py` now checks coverage against the frozen plan:
  - every required catalog must supply every patched and control path, each with at least 3 admissible pairs
  - MR1b must be observed in every admissible pair of every patched path
  - a run that is missing either fails, and so does a run with no rows at all
- `protocol_v2_mutation_report.py`:
  - a selected mutant or baseline that never ran is now an issue
  - a relation present in only one of the paired runs is an issue, not a detection

### Mutation verdict extraction

Source: `docs/protocol-v2-freeze.md`, commit `714f7787149bc963db66b8245f8770e5f8d973d6` (2026-12-09T03:04:26Z), blob `5344ad0a27550eb3f0eb2b164a49a827d21a58da`, lines 64–70.

## Amendment 2 (2026-12-08, analysis only)

While producing the batch 2 E8 report, `results_from_logs.py` reported dh-m2 and dh-m3 as missed in all three repetitions, although every one of those jobs had failed the integrity gate (job conclusion `failure`). The cause: the gate message is printed on stderr, which the GitHub log placed before the path's stdout markers, so the message was attributed to no path.

The rebuild script now re-derives each path's gate verdict from its stdout markers (MMHIST, MMREL, MMCAL, MMORACLE) using the harness's own rules. It cross-checks the result against the stderr gate messages and marks any disagreement as `log_inconsistent`, so the analysis fails closed.

The measurement code is unchanged. Re-running the analysis left the batch 1 E6 result unchanged and turned the six gate-channel detections into `detected`, matching the job conclusions.

### Graph timeout

Source: `docs/protocol-v2-freeze.md`, commit `970cc0194abee4401c4dea9a75f61c39641b05ee` (2026-12-09T06:14:57Z), blob `3a583195f9c4b880dc05ad5b03e2defc3234e10f`, lines 72–83.

## Amendment 3 (2026-12-08, measurement runner timeout)

In batch 3, repetition 1 of `graph-datahub-chain-500` stopped before producing an observation, on the first attempt and on its one rerun: the DataHub ingestion subprocess hit the fixed 300 s cap (`metamorphic_native.py`), which was sized for the 4-node native suites. Repetitions 2 and 3, and all three repetitions of `graph-openmetadata-chain-500`, finished within the cap. No result from the failed job was used.

- The cap is now an adapter attribute, `ingest_timeout`, still 300 s for every non-graph suite.
- The graph runner sets it from graph size (`protocol_v2_graph.ingest_timeout`): 300 s up to 100 nodes, 4 s per node above that (2000 s at 500 nodes). A cap can only stop a run; it does not change what a run that finishes observes. The completed batch 3 cases therefore stand as reported, including the 500-node runs that finished under the old cap.
- The outer per-case cap in `protocol_v2_matrix.py` now scales the same way (`case_timeout`), and the catalog graph jobs in `protocol-v2-live.yml` get 240 minutes instead of 180.
- Each case report records `ingest_timeout_seconds`; each execution receipt records `case_timeout_seconds`.

The cap limits how long a job may run. It is not a measurement threshold: polling, oracles, admissibility and verdicts are unchanged.

Rerun after this freeze: `protocol-v2-live.yml`, cases `["graph-datahub-chain-500"]`, `max_reps` 1, which selects repetition 1 only (1 job). Repetitions 2 and 3 keep their batch 3 results.

### Multi-writer configuration

Source: `docs/protocol-v2-freeze.md`, commit `970cc0194abee4401c4dea9a75f61c39641b05ee` (2026-12-09T06:14:57Z), blob `3a583195f9c4b880dc05ad5b03e2defc3234e10f`, lines 89–108.

- **Setup:** OpenMetadata 2.1.1, patched connector (the merged fixes, as in the E6 post arm), so a view's withdrawal is applied.
- **Writers on the view `out`:**
  - W1: native PostgreSQL view lineage (source `ViewLineage`, `overrideViewLineage: true`)
  - W2: a second tool writing through the lineage API (source `Manual`)
- **Runner:** `scripts/protocol_v2_multiwriter.py`, run by the `multiwriter` job in `protocol-v2-fixes.yml` (selected with `catalogs: ["multiwriter"]`; the default catalogs and batch 1 jobs are unchanged).
- **Expected store:** source-scoped replacement, meaning the union of each writer's last assertion.
- **Admissibility:**
  - A fresh namespace that writes only the final assertions must equal that union (integrity gate).
  - The history's initial union must be observed.
  - Every read must be stable.

| History | Steps | Expected | Kind |
|---|---|---|---|
| mw1 disjoint, partial | W1 {a,b}; W2 {c}; W1 {a} | {a,c} | defect-capable |
| mw2 disjoint, empty | W1 {a}; W2 {c}; W1 {} | {c} | defect-capable |
| mw3 API withdraws | W1 {a}; W2 {c}; W2 {} | {a} | defect-capable |
| mw4 overlap, view writes last | W1 {a}; W2 {a}; W1 {a}; W1 {} | {a} | characterization |
| mw5 overlap, API writes last | W1 {a}; W2 {a}; W1 {} | {a} | characterization |
| mw6 overlap, API withdraws | W1 {a}; W2 {a}; W2 {} | {a} | characterization |
| mw7 as mw6, then the view re-runs | W1 {a}; W2 {a}; W2 {}; W1 {a} | {a} | characterization |

## Extended evaluation outcomes

The following outcomes refer to the reported repetitions and the recorded definitions above. Contract interpretations follow the evidence-tiered assignments in the article.

| Prediction | Outcome | Observations |
|---|---|---|
| P10 | Supported | Final-dependency retention persisted at the delayed read and API-server restart on the four specified paths; DataHub dbt is a characterization. |
| P11 | Supported | DataHub UPSERT MR9a/c differences persisted. |
| P12 | Supported | No authoritative-store verdict changed across nine paths and three repetitions. |
| P13 | Supported | No inconclusive histories on any of the nine paths. |
| P14 | Supported | Retention remained on the two OpenMetadata 2.1.1 override paths before applying the fixes. |
| P15 | Supported, with P17 distinction | Both merged OpenMetadata fixes removed retention; MR7 changed on the patched dbt path, with other verdicts and controls unchanged. |
| P16 | Supported, with P17 distinction | Both proposed DataHub patches removed retention; MR7 changed on the patched dbt path, with other verdicts and controls unchanged. The dbt result remains a characterization. |
| P17 | Supported | Both patched dbt paths changed MR7 from holds to differs in all three repetitions. |
| P18 | Supported, broader than predicted | OpenMetadata index observations included both deleted edges retained and current edges omitted (20/168 at each phase). |
| P19 | Supported | SQL Server failed parsing; DataHub 1.5.0 UPSERT was admissible at both budgets and reproduced R4. The original UPSERT integrity failure did not recur. |
| P20 | Supported | The relations detected both retention faults and the fresh-state gate detected both single-ingestion faults, each in three repetitions; both controls remained silent. |
| P21 | Partially supported | All 36 final-withdrawal replacement runs exhibited retention; all six partial-withdrawal and six additive runs behaved as required. Idempotency held and single-catalog differential comparisons were not applicable. |
| P22 (refined) | Supported | All seven sequential writer histories matched the refined expectation in three reported repetitions. |

The [reproduction guide](protocol-v2-reproduction.md) maps the observations to their preserved run archives.
