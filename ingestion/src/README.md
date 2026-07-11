# Ingestion source

Implement source adapters and batch logic here. Keep extraction separate from
storage, pass configuration explicitly, preserve source provenance, and expose
functions that can be tested with minimized fixtures. Document batch identity,
watermarks, late data, deletion, and replay behavior beside the implementation.
