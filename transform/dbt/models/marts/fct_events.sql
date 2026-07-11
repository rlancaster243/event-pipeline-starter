-- Grain: one row per valid event.

select
    event_id,
    event_timestamp,
    event_date,
    user_id,
    application_id,
    event_type,
    country_code,
    content_type,
    success,
    ingested_at
from {{ ref('int_valid_events') }}
