-- Teaching scaffold: this model intentionally returns zero rows.
-- Grain: one row per example source record, keyed by example_id.
-- Replace this select with a real source-conformed model, then update schema.yml
-- and docs/data-contracts.md while preserving an explicit grain and key.

select
    cast(null as text) as example_id,
    cast(null as timestamp) as observed_at
where 1 = 0
