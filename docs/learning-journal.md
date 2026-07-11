# Learning journal

## 2026-07-11 — deterministic anomalies and idempotency

Prediction: 50,000 generated lines would become fewer raw rows because ten null
IDs are rejected and twenty duplicate IDs are collapsed, then clean models
would remove ten invalid types and ten future timestamps.

Evidence: the clean reference run read 50,000 lines, retained 49,970 raw and
staging rows, and published 49,950 valid intermediate and fact rows. It also
produced 4,998 user rows and 33,553 daily engagement groups. An immediate second
pipeline run accepted zero new rows and retained the same relation counts.
Observed, not guaranteed: those counts depend on the committed seed and current
date remaining earlier than the deliberately future 2099 timestamps.

Principle: stable business keys plus transactional anti-join loading make batch
replay safe, while separating observable staging from clean intermediate data
prevents source anomalies from silently disappearing.

## 2026-07-11 — warning policy

Prediction: globally enabling warning-as-error would make the intentionally
dirty fixture impossible to validate even though clean outputs were correct.

Evidence: normal dbt selection surfaces the source accepted-values warning.
The `strict_build` selector excludes only its
`source_anomaly_observation` tag and runs with `--warn-error`; accepted-values,
future-time, uniqueness, relationships, and aggregate tests on clean layers
still execute.

Principle: quality exceptions should be narrow, named, and observable rather
than weakening checks globally. This project can now distinguish an expected
source observation from a publication failure without special-casing model
logic.

## 2026-07-11 — local architecture tradeoff

DuckDB and Make/Python orchestration keep the full path inspectable and
credential-free. The tradeoff is no scheduler, distributed execution,
multi-writer coordination, cloud durability, or real-time processing. The
decision and alternatives are recorded in
[ADR 0001](decisions/0001-local-warehouse-and-orchestration.md).

The main uncertainty is scaling beyond a learning fixture. A bounded next
experiment is to benchmark generation, transactional load, and dbt build at
larger counts while measuring elapsed time and peak memory. Airflow is not used;
scheduling should be introduced only after an actual cadence, retry, or
operational ownership requirement is observed.
