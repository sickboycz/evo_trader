# Prompt 02 — Protocols & contracts (event sourcing)

Implement:
- canonical event schema (type, ts, step, payload, hash_prev optional)
- run_meta + manifest formats
- frames row schema for Unity (no raw JSON blobs)
- lookup formats: families, states, farms, strategies, projects
- validation tool: validate exported artifacts against JSON schema

Deliver:
- `protocol/schemas/*.json`
- `engine_py/export/validate.py`
- a smoke exporter generating dummy run artifacts that validate.
