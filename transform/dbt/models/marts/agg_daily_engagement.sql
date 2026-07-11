-- Grain: one row per event date, application, and country.

with valid_events as (
    select * from {{ ref('int_valid_events') }}
),

daily_engagement as (
    select
        event_date,
        application_id,
        country_code,
        count(*) as event_count,
        count(distinct user_id) as active_users,
        sum(case when event_type = 'interaction' then 1 else 0 end) as interaction_count,
        sum(case when event_type = 'completion' then 1 else 0 end) as completion_count,
        sum(
            case when event_type = 'completion' and success then 1 else 0 end
        ) as successful_completion_count
    from valid_events
    group by event_date, application_id, country_code
)

select
    event_date,
    application_id,
    country_code,
    event_count,
    active_users,
    interaction_count,
    completion_count,
    successful_completion_count,
    case
        when completion_count = 0 then 0.0
        else successful_completion_count::double / completion_count
    end as completion_rate
from daily_engagement
