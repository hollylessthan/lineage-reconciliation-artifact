# Release-specific refresh contract evidence

The assignments apply C1–C3 to individual ingestion operations rather than entire products. Documentation and configuration establish intended semantics; implementation can support an interpretation, and subsequent maintainer fixes provide corroboration. Observed behavior alone does not establish a guarantee. The [contract and prediction record](contract-and-predictions.md) and [round-2 record](round2-plan.md) contain the original source inspections and predictions, including P7 for the DataHub PATCH release comparison.

## Release-level matrix

D = documented/configuration intent; I = implementation-supported interpretation; M = later merged maintainer fix; U = unresolved. Source links below use resolved commits where inspected. DataHub Python package builds 1.7.0.19 and 1.5.0.19 are not identical to the server tags: the inspected v1.7.0 and v1.5.0 source snapshots are **corroborating release-line evidence**, not proven byte-identical package sources. The original contract record gives line numbers in the installed newer package; exact wheel-to-commit mapping and older package source hashes are not established here.

| Path / tested release | Evidence and boundary | Evidence tier / assignment |
|---|---|---|
| DataHub dbt, server 1.8.0 / client 1.7.0.19 | [v1.7.0 configuration](https://github.com/datahub-project/datahub/blob/7f81ccbfe27b9acc947f5f600fcf9ddb72138a80/metadata-ingestion/src/datahub/ingestion/source/dbt/dbt_common.py#L700-L702); [empty guard](https://github.com/datahub-project/datahub/blob/7f81ccbfe27b9acc947f5f600fcf9ddb72138a80/metadata-ingestion/src/datahub/ingestion/source/dbt/dbt_common.py#L3554-L3555). Configuration describes non-dbt sibling, not empty dbt node replacement. The installed package inspection identifies lines 901–904 and 4679. | I: Replace nonempty; U: empty |
| DataHub dbt, server 1.5.0 / client 1.5.0.19 | [v1.5.0 configuration](https://github.com/datahub-project/datahub/blob/7f3833ba1334d8cd208b09c87a9eddccffc6c6ca/metadata-ingestion/src/datahub/ingestion/source/dbt/dbt_common.py#L603-L605); [empty guard](https://github.com/datahub-project/datahub/blob/7f3833ba1334d8cd208b09c87a9eddccffc6c6ca/metadata-ingestion/src/datahub/ingestion/source/dbt/dbt_common.py#L3087-L3088). Same boundary. | I: Replace nonempty; U: empty |
| DataHub SQL views, server 1.8.0 / client 1.7.0.19, default | [v1.7.0 field description](https://github.com/datahub-project/datahub/blob/7f81ccbfe27b9acc947f5f600fcf9ddb72138a80/metadata-ingestion/src/datahub/ingestion/api/incremental_lineage_helper.py#L142). Disabled restates lineage per run. Installed-package inspection: lines 252–256. Applies to tested engines through shared configuration; empty case inferred from run restatement. SQL Server inadmissible. | D/I: Replace; sensitivity U for empty |
| DataHub SQL views, server 1.5.0 / client 1.5.0.19, default PostgreSQL | [v1.5.0 field description](https://github.com/datahub-project/datahub/blob/7f3833ba1334d8cd208b09c87a9eddccffc6c6ca/metadata-ingestion/src/datahub/ingestion/api/incremental_lineage_helper.py#L177). Same run-restatement wording; empty case inferred. | D/I: Replace; sensitivity U for empty |
| DataHub incremental PostgreSQL view, 1.8.0 / 1.7.0.19 | Same v1.7.0 field description; incremental to existing lineage. | D: Additive |
| DataHub UPSERT/PATCH OpenLineage, server 1.8.0 | Original inspection: DatahubOpenlineageProperties.java:37 and DatahubJob.java:212–218; per-event empty aspect clears edges; PATCH adds. [Run cycle](https://github.com/OpenLineage/OpenLineage/blob/938b4280d3f14e368b2aceefe07e2ff468e308de/website/docs/spec/run-cycle.md#L29) explicitly describes within-run accumulation. [Released converter, lines 203–283](https://github.com/datahub-project/datahub/blob/faab576d96cbdb27b8344a755e0bc0f42fdc9c15/metadata-integration/java/openlineage-converter/src/main/java/io/datahubproject/openlineage/dataset/DatahubJob.java#L203-L283), covering both the PATCH and UPSERT branches. The maintainer comment at [lines 212–218](https://github.com/datahub-project/datahub/blob/faab576d96cbdb27b8344a755e0bc0f42fdc9c15/metadata-integration/java/openlineage-converter/src/main/java/io/datahubproject/openlineage/dataset/DatahubJob.java#L212-L218) states that in UPSERT mode emitting the empty aspect is the only way to clear edges a job no longer has. | D/I: Replace per event / Additive PATCH; external D for MR9 |
| DataHub UPSERT/PATCH OpenLineage, server 1.5.0 | Round-2 P7 describes older converter; original UPSERT inadmissible, E12 diagnostic admissible. [Released converter, lines 195–258](https://github.com/datahub-project/datahub/blob/7f3833ba1334d8cd208b09c87a9eddccffc6c6ca/metadata-integration/java/openlineage-converter/src/main/java/io/datahubproject/openlineage/dataset/DatahubJob.java#L195-L258). Same external run-cycle evidence; this release has no corresponding source comment. | I: Replace per event / Additive PATCH; external D for MR9 |
| OpenMetadata dbt default, ingestion 2.0.7.0 | [PR 24827](https://github.com/open-metadata/OpenMetadata/pull/24827) documents the additive default; no replacement promise. | D: Additive |
| OpenMetadata dbt override, ingestion 2.0.7.0 | [sink](https://github.com/open-metadata/OpenMetadata/blob/744c5236bf840e131f091614450a7e892f877382/ingestion/src/metadata/ingestion/sink/metadata_rest.py#L613-L658) deletes by source before edge write; [PR 37429](https://github.com/open-metadata/OpenMetadata/pull/37429) explicitly fixes empty case. | I/M: Replace |
| OpenMetadata dbt override, ingestion 1.13.6.3 | [older sink](https://github.com/open-metadata/OpenMetadata/blob/e9ba578333a244285afa2ea50be4d70ba49deb77/ingestion/src/metadata/ingestion/sink/metadata_rest.py#L589-L619) contains same delete-by-source mechanism; later PR 37429 corroborates intent, not a backport claim. | I/M: Replace |
| OpenMetadata override views, ingestion 2.0.7.0 | [schema](https://github.com/open-metadata/OpenMetadata/blob/744c5236bf840e131f091614450a7e892f877382/openmetadata-spec/src/main/resources/json/schema/metadataIngestion/databaseServiceQueryLineagePipeline.json#L74-L78), [sink](https://github.com/open-metadata/OpenMetadata/blob/744c5236bf840e131f091614450a7e892f877382/ingestion/src/metadata/ingestion/sink/metadata_rest.py#L613-L658), installed-package inspection: lineage_processors.py:403; [PR 37430](https://github.com/open-metadata/OpenMetadata/pull/37430) fixes empty withdrawal. Applies across six tested engines. | D/I/M: Replace |
| OpenMetadata override PostgreSQL view, ingestion 1.13.6.3 | [older schema](https://github.com/open-metadata/OpenMetadata/blob/e9ba578333a244285afa2ea50be4d70ba49deb77/openmetadata-spec/src/main/resources/json/schema/metadataIngestion/databaseServiceQueryLineagePipeline.json#L74-L78), [older sink](https://github.com/open-metadata/OpenMetadata/blob/e9ba578333a244285afa2ea50be4d70ba49deb77/ingestion/src/metadata/ingestion/sink/metadata_rest.py#L589-L619), later PR 37430 corroborates intent. | D/I/M: Replace |
| OpenMetadata override dbt/view, ingestion 2.1.1.0 (E6/E3-MW) | [schema](https://github.com/open-metadata/OpenMetadata/blob/69b4f4211cb35ae92d48a50c3f1d3da073520db7/openmetadata-spec/src/main/resources/json/schema/metadataIngestion/databaseServiceQueryLineagePipeline.json#L74-L78), [sink](https://github.com/open-metadata/OpenMetadata/blob/69b4f4211cb35ae92d48a50c3f1d3da073520db7/ingestion/src/metadata/ingestion/sink/metadata_rest.py#L620-L665), paired patches. Overlapping writers lack documented ownership guarantee. | D/I/M: Replace within source; U overlap |
| OpenMetadata OpenLineage, 1.13.6 and 2.0.7 | The released configuration explicitly specifies COMPLETE-only processing by default: [1.13.6](https://github.com/open-metadata/OpenMetadata/blob/e9ba578333a244285afa2ea50be4d70ba49deb77/openmetadata-spec/src/main/resources/json/schema/configuration/openLineageSettings.json#L19-L25), [2.0.7](https://github.com/open-metadata/OpenMetadata/blob/744c5236bf840e131f091614450a7e892f877382/openmetadata-spec/src/main/resources/json/schema/configuration/openLineageSettings.json#L19-L25). No explicit withdrawal guarantee. | U withdrawal; documented COMPLETE-only deviation |
| Marquez 0.51.1 | [OpenLineageDao.java](https://github.com/MarquezProject/marquez/blob/27a4a1357d9078bc4e6738524dfe5ba9d77aa2df/api/src/main/java/marquez/db/OpenLineageDao.java#L371-L400) marks empty inputs/outputs obsolete; original inspection: JobVersionDao.java:216–235. | I: Replace per completed job version |
| ODD platform 0.29.0 / odd-dbt 0.2.13 | [Released platform source](https://github.com/opendatadiscovery/odd-platform/blob/f12b8fbc25357608666eb998913c9668a8d17b1b/odd-platform-api/src/main/java/org/opendatadiscovery/oddplatform/service/LineageServiceImpl.java#L126-L133) deletes previous paths by establisher. The pre-run source inspection recorded that DbtLineageMapper always emits the model output; exact odd-dbt package-to-commit mapping is unresolved. | I: Replace |

## Upstream corroboration (status as of 11 December 2026)

| Mechanism | PR | Status | Commit |
|---|---|---|---|
| R1 DataHub views | [21105](https://github.com/datahub-project/datahub/pull/21105) | Open proposal | head 469dff8286da197650261ab5c351fbc2500b16c0 |
| R3 DataHub dbt | [21104](https://github.com/datahub-project/datahub/pull/21104) | Open proposal | head 9fe556860f6b327ccd15c4040f3b80530dae6eb3 |
| R2 OM dbt | [37429](https://github.com/open-metadata/OpenMetadata/pull/37429) | Merged | 50f2e294eea8afcc1b1325c0ddf9e1dacbeb2be0 |
| R2 OM views | [37430](https://github.com/open-metadata/OpenMetadata/pull/37430) | Merged | 5c3512e6f2934b422474eaf4ec9d84722ac87a99 |

These are upstream status snapshots, not assertions that each head is the exact vendored patch. Patch identity is recorded separately in the frozen implementation and paired-run receipts.

## Sensitivity and ablation

Fixed protocol-v1 observations: 17 historical MR1b differences; withholding dbt-empty judgments leaves 15, additionally withholding DataHub view-empty judgments leaves 9, additionally withholding OM override judgments leaves 0. No edge set changes. The final case is a logical limit, not an extra experiment. R4 is separate.

The following table reconstructs the original eight alarms from protocol-v1 run 41354467241 and the two revised DataHub dbt MR1b differences from the same frozen observations. Each comparison differs in all three admissible repetitions.

| Path | Historical observed relation | Class under revised interpretation | Count |
|---|---|---|---:|
| DataHub OpenLineage PATCH 1.5.0 | MR4a | Additive | 1 |
| DataHub OpenLineage PATCH 1.8.0 | MR4a | Additive | 1 |
| DataHub incremental PostgreSQL view | MR4a, MR4b | Additive | 2 |
| OpenMetadata default dbt | MR4a, MR4b | Additive | 2 |
| OpenMetadata OpenLineage 1.13.6 | MR4a | Undetermined | 1 |
| OpenMetadata OpenLineage 2.0.7 | MR4a | Undetermined | 1 |
| DataHub dbt 1.5.0 | MR1b | Undetermined for empty | 1 |
| DataHub dbt 1.8.0 | MR1b | Undetermined for empty | 1 |

MR4a uses the same histories as MR1a; MR4b uses the same histories as MR1b. MR1c is unobserved on the original six ablation paths, and MR1b is unobserved on the four OpenLineage ablation paths. These counts are a lower bound. Six additive and four undetermined judgments are unsupported replacement judgments, not ten demonstrated false positives. See [the frozen ablation record](protocol-v1-ablation.md) and the preserved observations under `evidence/frozen/` for observation-level evidence and integrity verification.

## Scope and reproduction

The release-line source links do not establish byte-identical provenance for the DataHub Python wheels or odd-dbt package. Assignments are based on the study's source and documentation analysis, not independent adjudication. See [reproduction instructions](protocol-v2-reproduction.md) for the preserved observations and [execution costs](extended-evaluation-cost.md) for graph timing measurements.

