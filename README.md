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

### Design intent

This repository is a bounded local experiment whose aim is to learn the
formative processes and pitfalls of each stage in an event analytics pipeline —
from synthetic production through ingestion, modeling, and validation. It is not
a production platform; it makes grain, replay behavior, and quality failures
executable and inspectable in one project.

DuckDB was chosen for simplicity and testing: a single local file needs no
database server, credentials, or cloud provisioning, while still providing
transactions, SQL, primary keys, and native dbt integration. That keeps focus on
pipeline mechanics rather than infrastructure. Full tradeoffs are recorded in
[ADR 0001](docs/decisions/0001-local-warehouse-and-orchestration.md).

Scope is intentionally limited to synthetic batch data and Make/Python
orchestration. Airflow, cloud services, multi-writer loading, and real-time
processing are out of scope; see [Limitations](#limitations).

### Data lineage

```mermaid
flowchart LR
  subgraph synthesis [1_Synthesis]
    Gen["generate_events.py\nfixed seed + anomalies"]
  end

  subgraph rawFile [2_RawFile]
    JSONL["data/raw/events.jsonl\n50k JSONL lines"]
  end

  subgraph ingestion [3_Ingestion]
    Loader["load_events.py\ntransactional loader"]
  end

  subgraph warehouse [4_Warehouse]
    Raw["DuckDB raw.events\nPK on event_id"]
  end

  subgraph dbtStaging [5_dbt_Staging]
    Stg["stg_events\nnormalize + expose anomalies"]
  end

  subgraph dbtIntermediate [6_dbt_Intermediate]
    Int["int_valid_events\nfilter + dedupe valid IDs"]
  end

  subgraph dbtMarts [7_dbt_Marts]
    Fct["fct_events"]
    Dim["dim_users"]
    Agg["agg_daily_engagement"]
  end

  subgraph validation [8_Validation]
    DbtTests["dbt build + contracts/tests\nnormal + strict_build"]
    Pytest["pytest\n85 cases"]
  end

  Gen --> JSONL --> Loader --> Raw --> Stg --> Int
  Int --> Fct
  Int --> Dim
  Int --> Agg
  Fct --> DbtTests
  Dim --> DbtTests
  Agg --> DbtTests
  Loader --> Pytest
  Gen --> Pytest
```

### Pipeline stages

| Stage | Artifact / relation | What happens | Why | Pitfalls surfaced |
| --- | --- | --- | --- | --- |
| 1. Synthesis | [generate_events.py](ingestion/src/generate_events.py) → `data/raw/events.jsonl` | 50,000 deterministic rows with a fixed seed; deliberate anomalies (20 duplicate IDs, 10 null IDs, 10 invalid types, 10 future timestamps); atomic write/fsync/replace | Reproducible fixture without external APIs; anomalies teach where quality breaks | Partial writes, non-deterministic sources, hiding bad data in a happy-path-only fixture |
| 2. Raw file | `data/raw/events.jsonl` | Line-delimited JSON on disk between producer and loader | Inspectable handoff that mimics batch file landing | Schema drift, encoding issues, file-level vs row-level failure |
| 3. Ingestion | [load_events.py](ingestion/src/load_events.py) | Parse and validate structure; reject malformed rows; first-wins in-file dedupe; anti-join skip of existing IDs; single transaction insert | Idempotent replay; append-only raw history; structural rejects counted, not fatal | Duplicate semantics, timezone-naive timestamps, silent vs loud rejection, partial batch commits |
| 4. Raw warehouse | `raw.events` in `data/event_pipeline_starter.duckdb` | DuckDB table with primary key on `event_id`; retains source anomalies such as invalid types and future times | Durable warehouse boundary; raw preserves source fidelity for observability | Append-only immutability (no corrections/deletes), conflating raw acceptance with analytic validity |
| 5. Staging | [stg_events.sql](transform/dbt/models/staging/stg_events.sql) | Trim and normalize casing; derive `event_date` in UTC; one row per raw record | Clean presentation without dropping observable source problems | Normalization changing meaning; timezone/session assumptions |
| 6. Intermediate | [int_valid_events.sql](transform/dbt/models/intermediate/int_valid_events.sql) | Filter required keys, allowed event types, and non-future times; rank-dedupe by `ingested_at` | Single clean event grain for all downstream models | Splitting reject-at-load vs reject-at-transform; duplicate resolution policy |
| 7. Marts | [fct_events](transform/dbt/models/marts/fct_events.sql), [dim_users](transform/dbt/models/marts/dim_users.sql), [agg_daily_engagement](transform/dbt/models/marts/agg_daily_engagement.sql) | Event, user, and daily engagement grains with explicit metrics | Analyst-ready tables with documented grains | Grain drift, aggregate double-counting, metric definition ambiguity |
| 8. Validation | dbt selectors/tests + [project_tasks.py](scripts/project_tasks.py) | Normal dbt build (warn on tagged source anomaly); `strict_build` (warn-as-error otherwise); contracts and custom tests; pytest on generator, loader, and orchestration | Executable quality policy, not documentation-only | Warning fatigue vs strictness; tests that do not match real failure boundaries |

The generator writes 50,000 deterministic synthetic records. The loader rejects
malformed records, keeps the first occurrence of each `event_id`, and inserts
only IDs absent from `raw.events` in one transaction. dbt normalizes, filters,
models, and tests the retained data. Field-level rules and exact relation
grains are in [architecture](docs/architecture.md), [contracts](docs/data-contracts.md),
and [data model](docs/data-model.md).

### Orchestration

[scripts/project_tasks.py](scripts/project_tasks.py) implements the pipeline
behind the Makefile:

```text
make generate → make load → dbt build → strict_build → pytest
```

`make pipeline` reruns this path incrementally; an immediate second run accepts
0 rows and preserves relation counts, proving idempotency. `make rebuild` removes
generated artifacts first for clean-state reproduction and CI.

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
