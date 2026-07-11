-- Grain: one row per ingested event record.

with source_events as (
    select * from {{ source('raw', 'events') }}
),

normalized as (
    select
        nullif(trim(cast(event_id as varchar)), '') as event_id,
        cast(event_timestamp as timestamptz) as event_timestamp,
        cast(event_timestamp at time zone 'UTC' as date) as event_date,
        nullif(trim(cast(user_id as varchar)), '') as user_id,
        nullif(lower(trim(cast(application_id as varchar))), '') as application_id,
        lower(trim(cast(event_type as varchar))) as event_type,
        nullif(upper(trim(cast(country_code as varchar))), '') as country_code,
        lower(trim(cast(content_type as varchar))) as content_type,
        cast(success as boolean) as success,
        cast(ingested_at as timestamptz) as ingested_at
    from source_events
)

select * from normalized
