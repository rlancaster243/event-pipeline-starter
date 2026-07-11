# Event Pipeline Starter

Portfolio summary: [BADGE.md](BADGE.md)

## Problem

This project is an inspectable local reference for engineers learning how to
turn event records into trustworthy analytical tables. It demonstrates
deterministic generation, transactional and idempotent ingestion, explicit
model grains, and executable quality controls without external infrastructure.
See the [problem statement](docs/problem-statement.md) and
[source inventory](docs/source-inventory.md).

## Architecture

```text
Python generator -> JSONL -> idempotent loader -> DuckDB raw
  -> dbt staging -> intermediate -> dim/fact/aggregate -> dbt + pytest
```

The generator writes 50,000 deterministic synthetic records. The loader rejects
malformed records, keeps the first occurrence of each `event_id`, and inserts
only IDs absent from `raw.events` in one transaction. dbt normalizes, filters,
models, and tests the retained data. Details: [architecture](docs/architecture.md),
[contracts](docs/data-contracts.md), and [data model](docs/data-model.md).

## Model grains

| Relation | Exact grain |
| --- | --- |
| `raw.events` | One row per accepted unique `event_id` ever loaded. |
| `analytics_staging.stg_events` | One row per row in `raw.events`. |
| `analytics_intermediate.int_valid_events` | One row per unique valid `event_id`. |
| `analytics_marts.fct_events` | One row per valid `event_id`. |
| `analytics_marts.dim_users` | One row per non-null `user_id`. |
| `analytics_marts.agg_daily_engagement` | One row per `(event_date, application_id, country_code)`, including null country as the unknown group. |

## Prerequisites and setup

Linux and macOS, a POSIX shell, `make`, and Python 3.12 with `venv`/`ensurepip`
are required. On Debian/Ubuntu, install `python3.12-venv`, then run:

```bash
make setup
. .venv/bin/activate
```

`make setup` creates `.venv` and installs the exact versions in
`requirements.txt`; it requires network access to the configured package index.
No database server, credentials, or secrets are required.

## Run and rebuild

```bash
make rebuild          # remove generated artifacts, then run the complete pipeline
make pipeline         # incremental/idempotent run; preserves the existing database
make strict-transform # fail on warnings except the deliberate tagged source warning
make clean-artifacts  # remove generated JSONL, DuckDB, dbt, pytest, and typecheck artifacts
```

Both aggregate runs generate, load, run normal dbt validation, run strict dbt
validation, and execute pytest. Use `make rebuild` for clean-state reproduction
and CI; use `make pipeline` to prove rerun safety. The
[runbook](docs/runbook.md) covers diagnosis and recovery.

## Observed reference run

With the committed seed and default 50,000-record input, a clean local run
observed 50,000 rows read, 49,970 rows in raw and staging, 49,950 valid
intermediate/fact rows, 4,998 users, and 33,553 daily aggregate rows. An
immediate second `make pipeline` accepted 0 rows and preserved those relation
counts. These are observed values from the deterministic fixture, not general
volume guarantees; timestamps such as `ingested_at` and build time vary.

## Quality controls

The loader validates JSON shape, scalar types, timezone-aware timestamps, and
nonblank event IDs before a transactional insert. A primary key plus anti-join
makes ingestion idempotent. Enforced dbt contracts and source, uniqueness,
relationship, accepted-value, future-time, aggregate-grain, rate-bound, and unit
tests protect the models; pytest covers generation, loading, orchestration, and
layout.

Normal dbt build deliberately emits one warning because the fixture includes
invalid source event types. The warning is tagged
`source_anomaly_observation`; the `strict_build` selector excludes only that
observation and uses `--warn-error`, while clean-layer tests remain strict.

## Limitations

Data is synthetic, the warehouse is local DuckDB, and execution is a local
batch. There is no production retention or freshness SLA, multi-writer
coordination, correction/delete propagation, Airflow orchestration, cloud
deployment, or real-time processing.

## CI

GitHub Actions runs on every push and pull request via
[`.github/workflows/pipeline.yml`](.github/workflows/pipeline.yml). It installs
locked dependencies with Python 3.12 and runs a clean-state `make rebuild`.

## Origin

This project was developed in the
[Data Engineering Agent OS](https://github.com/rlancaster243/DE-project-1)
monorepo under `projects/event-pipeline-starter/`. The standalone repository
preserves the same layout, tests, and CI workflow.

Further evidence and rationale:
[learning journal](docs/learning-journal.md) and
[ADR 0001](docs/decisions/0001-local-warehouse-and-orchestration.md).
