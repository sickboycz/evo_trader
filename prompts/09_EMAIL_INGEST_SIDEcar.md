# Prompt 09 — Email ingest sidecar (daily digest)

Implement:
- sidecar that reads a mailbox via IMAP (configurable)
- extracts latest digest email (text + attachments metadata)
- sanitizes content
- produces structured digest document saved into run artifacts and RAG store

Deliver:
- `sidecars/email` with a CLI: `email_ingest --since 24h --out digest.json`
- engine integration: council loads digest if available
