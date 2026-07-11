# Event Pipeline Starter — Portfolio Badge

![DE Foundations](https://img.shields.io/badge/DE-Foundations-2563eb)
![Stack](https://img.shields.io/badge/stack-Python%20%7C%20DuckDB%20%7C%20dbt-059669)
![Idempotent](https://img.shields.io/badge/idempotent-proven-16a34a)
![Tests](https://img.shields.io/badge/tests-85%20pytest-16a34a)
![CI ready](https://img.shields.io/badge/CI-standalone%20workflow-6366f1)

A local, inspectable event analytics pipeline that turns synthetic JSONL into
tested dimensional tables — with deterministic generation, transactional
idempotent loading, explicit grains, and reproducible quality gates.

## One-line summary

Built a credential-free batch pipeline from synthetic events to DuckDB marts,
proving idempotent replay and contract-enforced data quality without external
infrastructure.

## What it demonstrates

| Competency | Evidence |
| --- | --- |
| Outcome, grain, and contracts before code | [Problem statement](docs/problem-statement.md), [data contracts](docs/data-contracts.md), [data model](docs/data-model.md) |
| Deterministic synthetic ingestion | [Generator](ingestion/src/generate_events.py) — 50,000 rows, fixed seed, controlled anomalies |
| Transactional idempotent loading | [Loader](ingestion/src/load_events.py) — first-wins dedupe, anti-join insert, one transaction |
| Layered dbt modeling | Staging → intermediate → `fct_events`, `dim_users`, `agg_daily_engagement` |
| Quality as executable policy | dbt contracts/tests, `strict_build` selector, 85 pytest cases |
| Operational thinking | [Runbook](docs/runbook.md), [ADR 0001](docs/decisions/0001-local-warehouse-and-orchestration.md), [learning journal](docs/learning-journal.md) |

## Architecture

```text
Python generator -> JSONL -> idempotent loader -> DuckDB raw.events
  -> dbt staging -> intermediate -> dim / fact / aggregate -> dbt + pytest
```

## Observed reference run

Deterministic fixture with seed `event-pipeline-starter-v1` and 50,000 input
lines. Counts are observed from a clean local run, not guaranteed for arbitrary
input.

| Metric | Value |
| --- | ---: |
| Lines read | 50,000 |
| Raw / staging rows | 49,970 |
| Valid intermediate / fact rows | 49,950 |
| Users (`dim_users`) | 4,998 |
| Daily aggregates | 33,553 |
| Second `make pipeline` accepted | **0** |

Anomalies are deliberate and documented: 20 duplicate IDs, 10 null IDs, 10
invalid event types, 10 future timestamps.

## Stack

Python 3.12 · DuckDB · dbt-duckdb · pandas · Faker · pytest · mypy · Make

No Postgres, Airflow, Docker, cloud services, or credentials required.

## Reproduce the evidence

```bash
make setup
. .venv/bin/activate
make rebuild          # clean-state end-to-end run
make pipeline         # incremental rerun; second run accepts 0 rows
make strict-transform # fail on warnings except the tagged source observation
make test             # 85 pytest cases
```

Standalone export: copy this directory to its own repository root and run the
workflow in [`.github/workflows/pipeline.yml`](.github/workflows/pipeline.yml).

## Curriculum mapping

Primary module: **01 — Foundations**

Also evidenced:

- **02 — Ingestion:** source fidelity, dedupe, idempotent replay
- **03 — Modeling:** staging/intermediate/mart layers with explicit grains
- **05 — Quality:** contracts, custom tests, narrow warning policy

## Design tradeoffs (intentional scope)

| In scope | Out of scope (documented) |
| --- | --- |
| Local batch pipeline | Real-time / streaming |
| Single-process DuckDB | Multi-writer coordination |
| Make + Python orchestration | Airflow scheduling |
| Synthetic learning data | Production SLAs and cloud ops |

Rationale: [ADR 0001 — local warehouse and orchestration](docs/decisions/0001-local-warehouse-and-orchestration.md)

## Portfolio copy blocks

**Short (elevator):**

> Built a local event analytics pipeline with deterministic ingestion, idempotent
> DuckDB loading, and dbt marts — 85 automated tests, zero external services.

**Medium (project bullet):**

> Designed and implemented an end-to-end event pipeline starter: synthetic JSONL
> generation with controlled anomalies, transactional idempotent loading into
> DuckDB, and dbt staging/intermediate/mart models with enforced contracts.
> Proved replay safety (0 rows on second run) and documented grains, tradeoffs,
> and quality policy in ADRs and a learning journal.

**Skills tags:**

`Python` · `SQL` · `dbt` · `DuckDB` · `Data modeling` · `Idempotent ingestion`
· `Data contracts` · `pytest` · `Data quality` · `Batch pipelines`

## Machine-readable metadata

Structured badge fields for dashboards or credential systems:
[`docs/de-badge.yml`](docs/de-badge.yml)
