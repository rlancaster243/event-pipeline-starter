-- Teaching scaffold: this model intentionally returns zero rows.
-- Grain: one row per published example entity, keyed by example_id.
-- Replace this projection with a named consumer-facing model, then update
-- schema.yml, docs/data-model.md, and the output contract.

select
    example_id,
    observed_at
from {{ ref('int_example') }}
where 1 = 0
