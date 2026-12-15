# Protocol v2 reproduction

## Offline analysis

From the root of this repository on Python 3.11 or later:

```sh
python scripts/verify_protocol_v2.py
python scripts/verify_frozen.py
python scripts/hash_snapshot.py --check
```

These commands use only the Python standard library. They verify the published evidence, not new catalog executions. To inspect the underlying normalized observations and run the original analysis scripts independently:

```sh
python scripts/verify_protocol_v2.py --extract /tmp/lineage-v2
python protocols/v2/scripts/protocol_v2_fix_compare.py /tmp/lineage-v2/48196078933
python protocols/v2/scripts/protocol_v2_mutation_report.py /tmp/lineage-v2/48210928004
```

The frozen scripts `analyze_protocol.py`, `results_from_logs.py`, `verify_protocol_artifacts.py`, and `audit_protocol_inventory.py` were original-run retrieval tools; their GitHub retrieval modes require access to the original experiment repository and are not part of the public offline reproduction.

The extraction directory must not already exist. The compressed JSON bundles are grouped by original run and contain artifact names, IDs and relative filenames. They do not require GitHub credentials. The complete tracked-file SHA-256 inventory protects the export.

## Optional unit tests

The evidence verification commands above require only the standard library. The frozen v2 unit-test suite is separate: all 133 tests can be discovered from `protocols/v2/`. Three tests in `tests/test_scoring.py` import the DataHub SDK's schema classes and require the `datahub` Python package provided by `acryl-datahub==1.7.0.19`. Other tests use `requests` and Jinja2. In an isolated Python environment:

```sh
cd protocols/v2
python -m pip install requests==2.32.3 Jinja2 acryl-datahub==1.7.0.19
python -m unittest discover -s tests -p 'test_*.py' -v
```

These unit tests do not require a running catalog. Without the DataHub SDK, the three scoring tests requiring it cannot run; the other 130 tests can run with the lightweight dependencies.

## Coverage and provenance

| Study component | Original run ID | Source commit | Included archives |
|---|---:|---|---:|
| E1 Persistence | 48196083444 | `3160d3e05a48f8362f3eb325c1b4f1b58d603124` | 9 |
| E6/E7 Patch validation | 48196078933 | `3160d3e05a48f8362f3eb325c1b4f1b58d603124` | 12 |
| E8 Mutation | 48210928004 | `93c96c551bfdd97c8a8163c12c61451a1b79973b` | 24 |
| E12 Exclusion diagnostics | 48210932227 | `93c96c551bfdd97c8a8163c12c61451a1b79973b` | 6 |
| E2/E3/E4/E10/E11 Graph and event cases | 48218164374 | `714f7787149bc963db66b8245f8770e5f8d973d6` | 77 |
| E3/E10 Chain-500 rerun | 48242274079 | `970cc0194abee4401c4dea9a75f61c39641b05ee` | 1 |
| E3 Multi-writer | 48242314891 | `970cc0194abee4401c4dea9a75f61c39641b05ee` | 3 |
| E9 Parse recovery | 48242318753 | `970cc0194abee4401c4dea9a75f61c39641b05ee` | 1 |

The source commit identifiers refer to the original experiment snapshot, not publicly resolvable commits. See [historical prediction and configuration records](protocol-v2-records.md), the [historical freeze manifests](../evidence/v2/freeze-history/), and [execution ledger](../evidence/v2/execution-ledger.json) for the associated chronology and freeze-check outcomes. The final frozen implementation is preserved under `protocols/v2/`; its 136 inputs and generated case manifest are verified by `protocol_v2_freeze.py verify`. The final protocol hash is `f7f05313aaf6948815539c9ac4298d5c67985bc2272814ca4726671177b37a9a`. The earlier measurements use the preceding frozen implementations; the graph rerun uses the size-scaled ingestion timeout, with unchanged scoring logic.

All 135 original archive bytes were checked against their GitHub Actions SHA-256 digests prior to export. The inventory records the original digests and the 133 included archives. Two chain-500 repetition-1 attempts timed out without a verdict and were excluded; the successful separate rerun supplies that case.

The exports retain normalized observations, stable-state flags and delays, contract and relation metadata, recorded diagnostics, build/image identities, and patch/mutation hash receipts. Raw server/ingestion logs, runtime configurations containing credentials, third-party project content, absolute runner/import paths, and redundant reachability outputs are omitted. Import paths were checked against the receipt's package root before omission. Mining classifications and minimal sanitized diagnostic excerpts are retained, but raw diagnostic log tails are not. See [parse diagnostics](../evidence/v2/parse-diagnostics.json) for the four repository groups; the excerpts were present in both the before- and after-recovery first adapter attempts for every event in each group. The three Jaffle events were classified as dependency failures; their retained tails contain only warnings and do not establish a semantic-layer root cause. Parser attribution is based on the archived diagnostics, not a fresh parse. The offline verifier recomputes relation verdicts, graph gates, expected graphs, reachability and same-configuration differential comparisons; it checks the paired patches, mutation outcomes, persistence, event repetitions, multi-writer results and diagnostic/mining counts.

For the release-specific contract assignments, see [contract evidence](contract-evidence.md). The [configuration provenance](protocol-v2-provenance.md) describes the configuration and analysis scope; [execution costs](extended-evaluation-cost.md) records the reported workflow durations.

## Expected results

- Original protocol: 28 paths, 26 admissible; 17 recorded MR1b differences (15 replacement failures under revised contracts and two characterizations), two separate event compatibility violations, and ten unsupported replacement judgments under revised contracts.
- Persistence: 387 histories per phase (late read and server restart); no authoritative-state changes; OpenMetadata search-index discrepancies.
- Patches: three paired repetitions per required path; retention disappears on the three replacement paths and the DataHub dbt characterization difference disappears; two dbt paths change MR7, while control verdicts remain unchanged.
- Mutants: four detected in all three repetitions, two valid controls silent in all three.
- Graph cases: 48 admissible runs, including 36 complete-withdrawal alarms, six partial-withdrawal holds and six additive holds under the conditioned oracle. All 21 matched cross-catalog pairs agree. Impact reaches 499 of 500 sources for the largest chain.
- Events: three paths, ten repetitions each; no within-path verdict disagreement.
- Multi-writer: seven histories in three repetitions; the shared-edge withdrawal case characterizes single-source ownership.
- Mining: 17 unresolved parses (14 compilation errors: 12 rejected source keys, one malformed YAML, one missing package macro; three dependency failures with undetermined underlying cause), six confirmed transitions and one changed identity.

## Optional live reproduction

The frozen scripts, fixtures, Docker Compose files, registry digest lock, upstream patches, and workflow/action definitions are in `protocols/v2/`. For isolated live replay, use these files as the root of a disposable checkout with the respective catalog and connector dependencies. The workflow files record exact commands and matrix inputs; they are preserved as definitions rather than automatically scheduled jobs in this public artifact. Live validation requires Docker, network access, and adequate runner resources. The offline analysis does not claim that a new live run has been performed.

### E9 parse-recovery input

From the public artifact root, prepare a disposable copy of the frozen implementation and map the retained mining input to the exact filename expected by the historical workflow:

```sh
replay=$(mktemp -d)
cp -R protocols/v2/. "$replay/"
mkdir -p "$replay/evidence/probes"
cp evidence/probes/dbt-history-mining.json "$replay/evidence/probes/dbt-history-mining-2026-11-01.json"
cd "$replay"
python scripts/protocol_v2_freeze.py verify
```

The retained mining JSON is byte-identical to the original input; its SHA-256 is recorded in the root snapshot inventory. This is the only external root-level input referenced by the reported v2 workflow definitions; generated reports and clones are created by the workflow. E9 uses `protocol-v2-mining.yml` with `development=false` and `remine=false`. The recorded extended parse-recovery environment resolved dbt-core 1.10.19, dbt-duckdb 1.10.1, dbt-bigquery 1.10.3, dbt-snowflake 1.10.8, dbt-databricks 1.10.19, and dbt-postgres 1.10.2 (run 48242318753, installation log). The workflow specifies version ranges rather than a complete dependency lock. Follow that workflow's parser installation and two commands in the disposable root. A new live replay needs access to the original public Git revisions and dependency packages; availability and version resolution may differ over time. Offline verification needs neither. The original workflow and frozen implementation are unchanged.
