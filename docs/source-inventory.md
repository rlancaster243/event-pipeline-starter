# Source inventory

## Synthetic event generator

The project owner provides the only source through
`ingestion/src/generate_events.py`. It is a local Python interface with no
authentication or external environment. One JSONL record represents one emitted
event and `event_id` is its producer key. `event_timestamp` is event time;
`ingested_at` is added later by the loader. There is no source update timestamp.

The committed defaults guarantee generation of 50,000 lines with seed
`20240229`: 20 duplicate IDs, 10 null IDs, 10 invalid event types, and 10 future
timestamps. The normal historical timestamps fall from 2020-01-01 through
2024-12-31 UTC; future anomalies fall in 2099. Generation atomically replaces
`data/raw/events.jsonl`, so the file is a reproducible fixture rather than an
append-only feed.

## Interface and schema

The source is UTF-8, newline-delimited JSON. Required fields are `event_id`,
`event_timestamp`, `user_id`, `application_id`, `event_type`, `country_code`,
`content_type`, and `success`. The loader requires string scalar fields, a
timezone-aware ISO timestamp, a boolean success value, and a nonblank event ID.
Malformed JSON, missing fields, wrong scalar types, naive timestamps, and
blank/null IDs are rejected before persistence.

## Change, correction, and retention behavior

Duplicate IDs in one file keep their first occurrence. IDs already in
`raw.events` are skipped, so a later record cannot correct an existing event.
The source has no deletion representation. Late historical events are accepted;
future timestamps reach raw but are excluded from valid analytical models.
Generated JSONL and DuckDB files remain until `make clean-artifacts` or
`make rebuild` removes them. There are no API rate limits or upstream retention
guarantees.

## Evidence and boundaries

Generator and loader unit tests verify deterministic anomalies, atomic writing,
schema rejection, transaction rollback, and idempotency. The default reference
run observed 50,000 lines read and 49,970 unique accepted IDs. Observed, not
guaranteed: row counts outside the fixed seed/count configuration and runtime on
other hardware. Because this source is synthetic, all records are
non-sensitive; introducing a real source requires a new owner, provenance,
privacy classification, extraction contract, and retention policy.
