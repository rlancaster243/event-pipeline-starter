-- Grain: one row per unique valid event.

with staged_events as (
    select * from {{ ref('stg_events') }}
),

valid_events as (
    select *
    from staged_events
    where event_id is not null
      and user_id is not null
      and application_id is not null
      and event_timestamp <= current_timestamp
      and event_type in ('foreground', 'impression', 'interaction', 'completion')
),

ranked_events as (
    select
        *,
        row_number() over (
            partition by event_id
            order by
                ingested_at desc,
                event_timestamp desc,
                user_id asc,
                application_id asc,
                event_type asc,
                country_code asc,
                content_type asc,
                success desc
        ) as event_occurrence
    from valid_events
)

select * exclude (event_occurrence)
from ranked_events
where event_occurrence = 1
