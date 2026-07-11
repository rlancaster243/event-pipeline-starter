# ADR 0001: Use DuckDB with Make and Python orchestration

- Status: Accepted
- Date: 2026-07-11

## Context

The project needs a complete, inspectable event pipeline that runs on a
developer's Linux or macOS machine with Python 3.12 and a POSIX shell. It must
demonstrate transactional, idempotent ingestion, dimensional SQL modeling, and
automated validation without requiring credentials or service provisioning.
The observed reference workload is 50,000 generated JSONL records and fits
comfortably in a local process.

## Options considered

1. DuckDB file storage with dbt-duckdb; fixed Make entry points backed by a
   Python task runner.
2. PostgreSQL with shell or Python orchestration. This adds a server lifecycle,
   credentials, ports, and cleanup for no demonstrated concurrency need.
3. Airflow orchestration over either warehouse. This adds scheduler, metadata
   database, and DAG operations before a schedule or distributed dependency
   requirement exists.
4. Direct shell-only orchestration. This is portable for simple commands but is
   less suitable for safe allowlisted cleanup, fixed path handling, and unit
   testing command order.

## Decision

Use a project-local DuckDB file as the raw and analytical warehouse. Use the
Makefile as the stable operator interface and `scripts/project_tasks.py` as the
single orchestration implementation. The Python runner owns absolute paths,
subprocess ordering, fail-fast behavior, dbt environment setup, and safe
artifact cleanup.

This applies the principles of choosing the smallest system that satisfies
measured requirements and keeping operational behavior executable and tested.
`make rebuild` is the clean-state entry point; `make pipeline` preserves state
to exercise idempotency.

## Consequences

Positive consequences:

- setup requires no database server, cloud account, secrets, or scheduler;
- DuckDB provides transactions, SQL, primary keys, and dbt integration;
- command order and cleanup boundaries are testable across paths with spaces;
- a single Python implementation avoids duplicated CI and local logic.

Negative consequences:

- the design does not provide multi-writer concurrency, remote durability,
  horizontal scaling, scheduling, or real-time ingestion;
- generated and warehouse state live on one machine;
- Make and POSIX shell support intentionally exclude native Windows operation;
- existing event IDs cannot be corrected or deleted by the append-only loader.

Review this decision when measured volume exceeds local resource limits, more
than one writer is required, data needs remote durability, or an operational
schedule/retry SLA is approved. Observed, not guaranteed: the current default
fixture completes successfully on the development environment; no production
capacity claim follows from that result.
