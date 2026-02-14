# Council Decision Framework (LLM Autonomy Boundaries)
Version: 1.0.0

## Purpose
Prevent “LLM as pilot” failure modes:
- hallucinated policy changes
- prompt injection from untrusted data
- non-reproducible backtests
- hidden liability

This framework defines **what the Council is allowed to do** in each runtime mode.

---

## Decision classes

### Class A — Advisory (always allowed)
Council may:
- summarize yesterday (NAV + Food + risk)
- highlight anomalies and drift
- propose experiments to run in the Venture Lab
- propose scenarios to test
- write council minutes

**Council output is non-binding.**

### Class B — Bounded Suggestions (requires human approval)
Council may propose bounded numeric adjustments:
- volatility target within [current ± Δ]
- exposure caps within [current ± Δ]
- turnover/trade-budget caps within [current ± Δ]
- venture allocation cap within [current ± Δ]

Rules:
- Every parameter has min/max bounds.
- Any suggestion outside bounds is automatically rejected and logged.
- Operator must approve via UI (“Accept / Adjust / Reject”).
- All proposals + approvals are immutable artifacts.

### Class C — Forbidden Automation (never autonomous)
Council may **not**:
- switch Paper -> Live automatically
- disable kill switch
- raise leverage above a hard ceiling
- change venue credentials or broker routing
- change slippage/fee physics
- delete audit artifacts

These require explicit operator action, and are logged.

---

## Determinism rules
### Replay / Calibration
- No internet tools.
- Moodix only.
- LLM calls are allowed only if their outputs are snapshotted in artifacts.
- Replays must never re-query an LLM; they must consume stored decisions.

### Forward / Live
- All LLM calls are fully logged:
  - model id + version
  - temperature/top_p/seed
  - full prompt context
  - full response verbatim
  - timestamp
- External inputs (news/email/discord) are stored with hashes.

---

## Prompt injection defenses
Treat email/news/discord as **untrusted**.
- Parse and store raw text.
- Strip or isolate instructions (“ignore previous…”, “buy now…”) from decision channels.
- Allowlist trusted senders for daily digest email.
- Use a “content firewall” prompt that forces the LLM to:
  1) extract claims and sources
  2) classify confidence
  3) propose bounded actions only

---

## Required logs / artifacts
- council_minutes.md
- council_decisions.json (schema-validated)
- override_log.json (when operator rejects/adjusts)
- llm_calls.jsonl (forward mode only)
