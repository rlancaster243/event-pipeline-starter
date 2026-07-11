# Runbook

## Ownership and normal operation

The project operator owns generation, ingestion, transformation, and local
outputs. There is no schedule or freshness SLA; runs are manually invoked local
batches. Event time in the default fixture is historical 2020–2024 with
deliberate future anomalies. Console output is the primary run log; dbt writes
artifacts under `transform/dbt/target` and logs under `transform/dbt/logs`.

For a clean publication, run `make rebuild`. Success means generation and load
complete, normal dbt validation reports only the deliberate source warning,
strict validation passes with that observation excluded, and pytest passes.
For an incremental rerun, run `make pipeline`; with the unchanged default
fixture, the loader should report zero accepted rows.

## Diagnosis

1. Identify the failed command and whether raw data or published marts changed.
2. Preserve the console error and inspect `transform/dbt/logs/dbt.log` for dbt
   failures. Do not delete artifacts before collecting this evidence.
3. Inspect the reported rows read/rejected/accepted and query `raw.events`
   read-only. Ordinary row-level rejections do not roll back or fail the load;
   valid rows in the same input still load. Database or system failures produce
   a nonzero exit, roll back the transaction, and should leave the pre-run count
   unchanged.
4. For model failures, use dbt's failing test name to locate the source, model,
   or singular test. The source accepted-values warning is expected; any clean
   layer warning/error is not.
5. For dependency failures, confirm Python 3.12, `venv`, `make`, and the
   committed lock are available. `make dbt-debug` checks the local profile.

Rows read and relation counts are observations. A suspected malformed line,
lock mismatch, or model regression remains a hypothesis until a minimized
fixture, loader error, dbt test, or pytest failure reproduces it. There is no
run ID or partition table; correlate a run by terminal output, source file,
database modification time, and dbt invocation artifacts.

## Recovery

- Retry an interrupted unchanged batch with `make pipeline`. Deterministic
  generation and the anti-join on `event_id` make this bounded and idempotent.
- Reproduce from nothing with `make rebuild`. This deliberately deletes the
  generated JSONL, local DuckDB database, and test/build caches before running.
- Remove local generated state without rerunning via `make clean-artifacts`.
- Re-run only strict dbt validation with `make strict-transform` after a model
  or test edit, provided the local database exists.

Do not use this loader for corrections or deletes: existing IDs are immutable.
Quarantine a changed source file if rejected rows are unexpected, and escalate
contract changes to the project owner before modifying accepted fields or
grains. There is no remote rollback; clean-state rebuild is the local rollback.

## Failure exercise and reference evidence

A minimized loader test injects a DuckDB failure after inserts and asserts
transaction rollback. The signal is a nonzero exit and unchanged raw state;
retrying after the database or system problem is corrected succeeds. Separate
tests prove malformed JSON, missing/wrong fields, and blank/null IDs are counted
as rejected rows without failing the load; duplicate IDs are skipped
deterministically.

The default clean run observed 50,000 rows read, 49,970 raw/staging rows, 49,950
valid/fact rows, 4,998 users, and 33,553 aggregates. The immediate second run
observed zero accepted rows. Observed, not guaranteed: those counts apply to the
committed deterministic fixture and are not production thresholds.
