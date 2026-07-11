# Data model

For each staging, intermediate, and mart model record:

- Model purpose and named consumers
- One-row grain and key
- Inputs with their grains
- Join cardinalities and how multiplication is prevented or detected
- Business rules, null semantics, units, and time-zone behavior
- History strategy and correction behavior
- Tests that protect keys, relationships, accepted values, and semantics

Add a small lineage diagram or table. Walk one representative record from raw
input to consumer output and show where each business rule is applied.
