# 07 Council + RAG + News + Email + Discord

## Council meeting (daily)
Inputs:
- yesterday performance report (NAV + food)
- risk report (DD, vol, CVaR, turnover)
- weather forecast (regime + volatility + tail risk)
- drift report (market similarity)
- daily email digest (curated)
- internal RAG retrieval of similar historical days and prior decisions

Outputs:
- policy slider adjustments (bounded)
- strategy promotion/rollback decisions
- experiment queue for venture lab
- go-live decision (paper/live)
- written minutes (artifact) + event log

## RAG teaching (offline vs online)
Backtest/calibration:
- Moodix LLM only (no internet)
- RAG uses internal library only: prior run cases, known macro calendar (optional local), stored papers
Forward real-time:
- Moodix + local LLM with internet permitted
- all external inputs must be stored (hash + timestamp) for audit

## Daily email ingestion
- A dedicated mailbox receives a curated daily “macro+news briefing”
- Email sidecar ingests, extracts text/attachments, produces a structured digest doc
- Digest is injected into Council RAG context before meeting
- Council can also post digest summary into Discord

## Discord chat (forward-only)
- A CouncilBot joins one channel (e.g., #council-chamber)
- Posts daily agenda, digest summary, and go-live status
- Supports slash commands:
  /status, /forecast, /checklist, /minutes, /ask, /pause, /resume
- Other bots may be present; CouncilBot focuses on governance and ops.

## Top.gg best practices (from the attached guide)
If you add third-party bots:
- evaluate ratings/reviews, uptime, update recency
- grant minimal permissions
- test in a private channel
- separate channels for bots (news vs council) to avoid spam
- prefer verified bots or self-hosted open-source bots for sensitive use cases
