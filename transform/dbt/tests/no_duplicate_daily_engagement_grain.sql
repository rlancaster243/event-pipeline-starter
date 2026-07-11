select
    event_date,
    application_id,
    country_code,
    count(*) as row_count
from {{ ref('agg_daily_engagement') }}
group by event_date, application_id, country_code
having count(*) > 1
