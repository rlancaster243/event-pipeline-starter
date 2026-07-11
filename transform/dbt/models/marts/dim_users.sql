-- Grain: one row per user.

with valid_events as (
    select * from {{ ref('int_valid_events') }}
),

user_activity as (
    select
        user_id,
        min(event_timestamp) as first_seen_at,
        max(event_timestamp) as last_seen_at,
        count(*) as total_events
    from valid_events
    group by user_id
),

country_frequency as (
    select
        user_id,
        country_code,
        count(*) as country_event_count
    from valid_events
    where nullif(trim(country_code), '') is not null
    group by user_id, country_code
),

ranked_countries as (
    select
        user_id,
        country_code,
        row_number() over (
            partition by user_id
            order by country_event_count desc, country_code asc
        ) as country_rank
    from country_frequency
)

select
    user_activity.user_id,
    user_activity.first_seen_at,
    user_activity.last_seen_at,
    ranked_countries.country_code as primary_country_code,
    user_activity.total_events
from user_activity
left join ranked_countries
    on user_activity.user_id = ranked_countries.user_id
   and ranked_countries.country_rank = 1
