# Architecture

## Context and boundaries

Everything runs inside one developer-controlled project. The Python process,
filesystem, DuckDB process, dbt-duckdb adapter, and pytest are local; no network
service or credential boundary exists after dependencies are installed.

```text
Python generator -> data/raw/events.jsonl -> Python idempotent loader
                                              |
                                              v
                                      DuckDB raw.events
                                              |
                                              v
dbt + pytest <- aggregate <- dim/fact <- intermediate <- staging
```

## Data flow

1. `make generate` atomically replaces JSONL with 50,000 deterministic source
   records, including deliberate anomalies.
2. `make load` parses each line, rejects structurally invalid records, stages
   valid records in 500-row chunks, keeps the first in-file occurrence of each
   ID, and anti-joins existing IDs. One transaction inserts one raw row per
   accepted unique `event_id`.
3. `stg_events` copies the raw grain while trimming and normalizing values and
   exposing source anomalies.
4. `int_valid_events` filters required keys, allowed event types, and future
   event times, then retains one row per valid `event_id`.
5. `fct_events` publishes that event grain; `dim_users` publishes one row per
   user; `agg_daily_engagement` publishes one row per UTC date, application,
   and country (including unknown).
6. Normal dbt tests expose the expected source warning. Strict dbt selection
   excludes only that tagged observation and treats every other warning as an
   error. pytest validates Python behavior and end-to-end boundaries.

Field-level rules and exact relation grains are in
[data contracts](data-contracts.md) and [data model](data-model.md).

## Failure boundaries

Generation uses write/fsync/replace, preventing a partial file from replacing a
valid fixture. Loading is transactional: parsing or database failure rolls back
the batch. An interrupted run can leave generation or loading complete before a
later dbt/test failure; rerunning `make pipeline` is safe because generation is
deterministic and loading skips existing IDs. The batch identity is the source
file content plus fixed seed, not a persisted run table. Console output, dbt
artifacts under `transform/dbt/target`, and pytest results provide run evidence.

## Constraints and decisions

[ADR 0001](decisions/0001-local-warehouse-and-orchestration.md) chooses DuckDB
and Make backed by a fixed Python task runner. This meets the measured need for
a portable, inspectable, credential-free local pipeline while retaining
transactional SQL and deterministic command ordering.

## Validation

`make structural-validation` validates layout and portability, `make typecheck`
runs strict mypy over ingestion, `make strict-transform` proves clean dbt
outputs, and pytest covers generator, loader, orchestration, and relation
behavior. `make rebuild` proves the complete clean-state path.

The reference run observed 49,970 raw/staging rows, 49,950 valid/fact rows,
4,998 users, and 33,553 aggregate rows; a second incremental run accepted zero.
Observed, not guaranteed: performance, resource use, and counts for a different
seed or input. Airflow is not used, and no scheduling or freshness guarantee is
implied.
