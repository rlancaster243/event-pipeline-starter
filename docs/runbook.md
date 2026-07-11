# Runbook

## Ownership and normal operation

Name the owner, expected schedule or invocation, data interval, normal duration,
freshness target, publication check, and dashboard/log locations.

## Diagnosis

For freshness, volume, contract, task, and dependency failures:

1. State the consumer impact to assess.
2. List read-only evidence to collect before changing state.
3. Show how to correlate run, task, batch, partition, and output.
4. Distinguish observations from hypotheses.

## Recovery

Document bounded retry, replay, and backfill commands with preconditions,
idempotency reasoning, expected effects, and verification. Include escalation
and rollback/quarantine conditions.

## Failure exercise

Describe one safe seeded failure, observed signals, evidence-based diagnosis,
recovery result, and improvement made afterward.
