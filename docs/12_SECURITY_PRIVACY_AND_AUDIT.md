# 12 Security, Privacy, and Audit

## Broker credentials
- never stored in Unity
- stored in sidecar env vars or secure vault
- rotate keys regularly

## Discord and external bots
- limit permissions (send/read history/embeds/slash commands)
- avoid admin/manage guild unless required
- for sensitive ops, prefer self-hosted custom bot

## Email ingest
- treat as untrusted input
- sanitize attachments, strip links
- store hash of raw email and parsed digest for audit

## Forensic integrity
- hash chain for events (optional but recommended)
- store run config snapshot and dataset hash
