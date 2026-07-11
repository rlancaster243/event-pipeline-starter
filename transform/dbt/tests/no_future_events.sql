select event_id, event_timestamp
from {{ ref('int_valid_events') }}
where event_timestamp > current_timestamp
