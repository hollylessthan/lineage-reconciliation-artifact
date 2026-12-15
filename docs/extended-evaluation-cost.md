# Extended evaluation execution-cost record

Execution cost is the sum of GitHub Actions job durations (`completed_at` minus `started_at`) for distinct executed jobs in the eight reported workflows. Orchestration, repeated attempts and expected mutation failures are included; development workflows are excluded. These are runner job-minutes, not wall-clock latency, billed cost, or isolated oracle runtime.

| Experiment (workflow run ID) | Distinct executions | Job-minutes | Conclusion counts |
|---|---:|---:|---|
| Patch validation (48196078933) | 12 | 207.77 | 12 success |
| Persistence (48196083444) | 9 | 312.43 | 9 success |
| Mutation (48210928004) | 25 | 277.57 | 19 success, 6 failure |
| Exclusion diagnostics (48210932227) | 6 | 55.72 | 6 success |
| Graph and event cases (48218164374) | 80 | 556.60 | 78 success, 2 failure |
| Chain-500 rerun (48242274079) | 2 | 24.97 | 2 success |
| Multi-writer (48242314891) | 3 | 30.58 | 3 success |
| Parse recovery (48242318753) | 1 | 44.97 | 1 success |
| Total | 138 | 1510.60 | 130 success, 8 failure |

The graph workflow API returns 158 records with distinct job IDs across two attempts, but 78 successful records repeat the same job names and start/end timestamps. They are counted once, using run ID, job name, start/end timestamps and conclusion as the execution key. Both distinct failed attempts and the separate successful rerun are included. The [execution ledger](../evidence/v2/execution-ledger.json) retains every API record with its inclusion decision. To recompute the total from the artifact root, run `python scripts/verify_execution_provenance.py`. The [reproduction guide](protocol-v2-reproduction.md) maps these runs to the included observation archives.


## Graph-scale job durations

Admissible chain repetitions from graph run 48218164374 and chain-500 rerun 48242274079 (job 148092064437). Durations are in minutes and include setup and catalog startup.

| Chain nodes | DataHub admissible repetitions | OpenMetadata admissible repetitions |
|---|---|---|
| 4 | 5.8, 6.2, 6.1 | 6.0, 6.7, 5.9 |
| 20 | 7.6, 7.8, 8.5 | 5.7, 5.9, 6.8 |
| 100 | 10.7, 10.9, 8.7 | 8.5, 7.2, 8.5 |
| 500 | 25 (extended-timeout rerun), 17.8, 16.6 | 10.0, 13.6, 15.3 |

An 11.0-minute failed-attempt duration is excluded from the admissible timings above. The 500-node DataHub case exceeded the original 300 s ingestion cap on two attempts and completed in 25 minutes under the extended 2,000 s cap. No CPU/memory or per-oracle cost measurements are claimed.
