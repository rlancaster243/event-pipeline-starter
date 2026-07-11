-- Teaching scaffold: this model intentionally returns zero rows.
-- Grain: one row per normalized example record, keyed by example_id.
-- Replace this projection with reusable transformation logic, then update
-- schema.yml and docs/data-model.md with join cardinality and grain evidence.

select
    example_id,
    observed_at
from {{ ref('stg_example') }}
where 1 = 0
