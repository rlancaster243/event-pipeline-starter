# Problem statement

## User and decision

The primary user is a data engineer learning or reviewing a complete local
event pipeline. The published fact, dimension, and aggregate tables let that
user inspect event activity, user history, and daily engagement while tracing
every result to a reproducible source fixture.

The risk addressed is not missing infrastructure; it is learning pipeline
concepts from disconnected examples that hide grain, replay behavior, and
quality failures. This repository makes those properties executable and
inspectable in one bounded project.

## Outcome and measurement

The bounded outcome is a clean-state local run that produces tested analytical
relations and can be rerun without duplicating raw events. The leading measure
is successful completion of normal and strict dbt builds plus pytest. The
outcome measure is stable raw and mart counts after an immediate incremental
rerun.

## Observed reference run

The default seeded run read 50,000 JSONL lines and produced 49,970 raw/staging
rows, 49,950 valid intermediate/fact rows, 4,998 user rows, and 33,553 aggregate
rows. A second run accepted 0 new rows. Observed, not guaranteed: these values
describe the committed deterministic fixture, not arbitrary input volumes or a
service-level objective.

## Scope and constraints

Included are a Python synthetic source, local JSONL, one transactional DuckDB
loader, dbt staging/intermediate/mart models, Make/Python orchestration, and
dbt/pytest validation on Linux and macOS with a POSIX shell. Synthetic event
time spans 2020 through 2024, plus ten deliberate future anomalies in 2099.

Excluded are sensitive or production data, Airflow, PostgreSQL, cloud services,
streaming, multi-writer loading, correction/delete propagation, dashboards,
and production freshness or retention commitments. The project owner owns all
local components. Runtime and storage cost are borne by the developer machine;
the default source volume is 50,000 records per generated file.

## Remaining uncertainty

DuckDB is sufficient for this single-process learning workload. Concurrent
writers, larger-than-memory source files, or a freshness requirement would need
measured experiments before changing the architecture. The next useful
experiment would benchmark load and dbt build duration at increasing input
sizes while recording peak memory; no current requirement justifies that work.
