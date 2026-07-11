select
    event_date,
    application_id,
    country_code,
    completion_rate
from {{ ref('agg_daily_engagement') }}
where completion_rate < 0
   or completion_rate > 1
   or completion_rate is null
