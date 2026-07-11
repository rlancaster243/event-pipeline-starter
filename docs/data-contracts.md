# Data contracts

The project owner is accountable for the local synthetic producer, ingestion,
and dbt outputs. No field is sensitive because the data is synthetic. Contracts
are enforced by dbt for every staging, intermediate, and mart model.

## Event datasets

`stg_events` has one row per raw record. `int_valid_events` and `fct_events`
have one row per unique valid `event_id`. `fct_events` is the event-level
publication boundary.

Blank or null event IDs and malformed structural records are rejected before
staging by the loader, including malformed JSON, non-object JSON, missing
fields, wrong scalar types, and invalid or timezone-naive timestamps. These
row-level rejections increment the reported statistics and do not fail the load.
Invalid event types and future timestamps on otherwise structurally valid
records are accepted into raw and staging, then removed from intermediate and
mart outputs.

| Field | Type | Null rule and meaning |
| --- | --- | --- |
| `event_id` | `VARCHAR` | Non-null; producer event key. |
| `event_timestamp` | `TIMESTAMP WITH TIME ZONE` | Non-null event time; clean outputs exclude future values. |
| `event_date` | `DATE` | UTC date of event time; non-null when event time is valid. |
| `user_id` | `VARCHAR` | Non-null user key. |
| `application_id` | `VARCHAR` | Non-null normalized application key in clean outputs. |
| `event_type` | `VARCHAR` | Non-null; clean outputs allow foreground, impression, interaction, or completion. |
| `country_code` | `VARCHAR` | Nullable; null means the trimmed source value was blank/unknown. |
| `content_type` | `VARCHAR` | Producer category; no domain is currently enforced. |
| `success` | `BOOLEAN` | Producer event outcome flag. |
| `ingested_at` | `TIMESTAMP WITH TIME ZONE` | Non-null warehouse load time. |

The source accepted-values test is deliberately warning-level because the
generator emits invalid event types to demonstrate observability. It is tagged
`source_anomaly_observation`. The intermediate accepted-values test remains an
error and proves clean outputs contain no such values.

For duplicate input records, the loader deterministically keeps the first
occurrence of each `event_id`; later in-file occurrences are skipped. Existing
raw IDs are immutable, so IDs already loaded are also skipped and deletes are
not propagated. Late historical events are accepted. Freshness has no SLA in
this local batch project; completeness is measured with raw, clean, and mart
row counts after each run.

## `dim_users`

Grain and key are one row per non-null `user_id`.

| Field | Type | Null rule and meaning |
| --- | --- | --- |
| `user_id` | `VARCHAR` | Non-null unique key. |
| `first_seen_at` | `TIMESTAMP WITH TIME ZONE` | Non-null minimum valid event time. |
| `last_seen_at` | `TIMESTAMP WITH TIME ZONE` | Non-null maximum valid event time. |
| `primary_country_code` | `VARCHAR` | Nullable when the user has no known country; otherwise highest frequency, ties by code ascending. |
| `total_events` | `BIGINT` | Non-null count of all valid user events. |

Blank and null countries are not ranking candidates. The final left join
preserves one dimension row for users that have no country candidate.

## `agg_daily_engagement`

The key and grain are `(event_date, application_id, country_code)`. A null
country is a valid “unknown country” group.

| Field | Type | Null rule and metric semantics |
| --- | --- | --- |
| `event_date` | `DATE` | Non-null UTC metric date. |
| `application_id` | `VARCHAR` | Non-null metric application. |
| `country_code` | `VARCHAR` | Nullable unknown-country grouping value. |
| `event_count` | `BIGINT` | Count of valid events. |
| `active_users` | `BIGINT` | Distinct valid-event users. |
| `interaction_count` | `HUGEINT` | Events whose type is interaction. |
| `completion_count` | `HUGEINT` | Events whose type is completion. |
| `successful_completion_count` | `HUGEINT` | Completion events with `success = true`. |
| `completion_rate` | `DOUBLE` | Successful completions divided by completions; `0.0` at a zero denominator. |

The singular duplicate-grain test, completion-rate bounds test, and unit metric
test enforce aggregate semantics.

## Validation modes and compatibility

Normal validation intentionally reports exactly the source anomaly warning:

```bash
dbt build --select "*" --project-dir transform/dbt --profiles-dir transform/dbt
```

Strict validation treats every remaining warning as an error while excluding
only the tagged expected observation:

```bash
dbt build --selector strict_build --warn-error \
  --project-dir transform/dbt --profiles-dir transform/dbt
```

The strict selector retains clean-layer error tests. Column removal, rename, or
type change is breaking and requires a documented migration; additive nullable
columns require contract and documentation updates before release.

Valid minimized event: `event_id=e1`, UTC event time, `user_id=u1`,
`event_type=interaction`. Invalid minimized event: blank `event_id`; the loader
rejects it before staging.
