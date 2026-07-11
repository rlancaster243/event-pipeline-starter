# Data contracts

Create one section per important dataset:

- Producer, consumers, and accountable owner
- Purpose and publication boundary
- One-row grain and candidate/primary key
- Field names, types, null semantics, units, and sensitive classifications
- Event-time and update-time behavior
- Freshness and completeness expectations with measurement method
- Duplicate, late, corrected, and deleted-record semantics
- Schema compatibility and deprecation policy
- Quality checks, severity, and response owner

Include one valid and one invalid minimized example. Link each enforced
invariant to its test or quality check; explain intentionally unenforced
expectations and their risk.
