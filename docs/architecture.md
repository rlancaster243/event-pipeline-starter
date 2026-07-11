# Architecture

## Context and boundaries

Draw or describe the smallest source-to-consumer flow. Label system boundaries,
owners, data stores, execution engines, and trust boundaries.

## Data flow

For every transition, link the input and output contracts, state the grain, and
explain whether the step copies, validates, transforms, or publishes data.

## Failure boundaries

Describe what can partially succeed, what is safe to retry, how batches or data
intervals are identified, and where evidence is captured.

## Constraints and decisions

Link decisions from `decisions/`. Explain which measured constraint each
component addresses and which simpler option was considered.

## Validation

List the command or artifact that proves each boundary works. Mark assumptions
as assumptions and name the evidence needed to promote them to guarantees.
