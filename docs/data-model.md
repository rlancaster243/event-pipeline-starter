# Data model

## Lineage and schemas

`raw.events` → `analytics_staging.stg_events` →
`analytics_intermediate.int_valid_events` → `analytics_marts.fct_events`,
`analytics_marts.dim_users`, and `analytics_marts.agg_daily_engagement`.

The `analytics` prefix comes from the active target schema. Each custom layer is
appended to that sanitized prefix, so another target cannot overwrite these
relations.

| Model | Grain and key | Purpose and consumers |
| --- | --- | --- |
| `stg_events` | One row per ingested raw record; `event_id` is expected non-null | Normalize source values while retaining observable source anomalies; consumed by `int_valid_events`. |
| `int_valid_events` | One row per unique valid `event_id` | Reject unusable records and retain the latest ingestion of a duplicate; consumed by all marts. |
| `fct_events` | One row per valid `event_id` | Publish event-level facts for analysts. |
| `dim_users` | One row per `user_id` | Publish lifetime event activity and a deterministic primary country. |
| `agg_daily_engagement` | One row per `(event_date, application_id, country_code)` | Publish daily engagement metrics for reporting. |

## Rules and history

- `event_timestamp` and `ingested_at` are `TIMESTAMP WITH TIME ZONE`.
  `event_date` is a `DATE` derived after explicit UTC conversion, independent
  of the DuckDB session timezone.
- Identifiers are trimmed; application, event, and content categories are
  lowercase. Country codes are trimmed and uppercased. Blank countries become
  null and mean “unknown.”
- The clean layer requires non-null event, user, and application identifiers,
  an allowed event type, and an event timestamp no later than build time.
- Duplicate event IDs are ordered by `ingested_at`, then event timestamp and
  stable value tie-breakers. Only rank one survives.
- `dim_users` aggregates all valid events. Primary-country ranking excludes
  null candidates, ranks event count descending, then country code ascending.
  A left join preserves users with no known country.
- Models rebuild current state from the append-only raw table. Source
  corrections using an existing event ID are not loaded; deletions are not
  represented.

## Aggregate semantics

`event_count` and `active_users` are `BIGINT`; DuckDB's summed conditional
counts are `HUGEINT`. `active_users` is distinct users in the grain.
`interaction_count` and `completion_count` count their respective event types.
`successful_completion_count` counts successful completion events only.
`completion_rate` is `successful_completion_count / completion_count` as
`DOUBLE`, or `0.0` when there are no completions.

Key, relationship, accepted-value, future-time, metric-bound, and duplicate
aggregate-grain tests protect these rules. Enforced model contracts protect the
documented names and types.
