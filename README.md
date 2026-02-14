# Unity EvoCiv Trader — Master Pack v1 (2026-02-14)

This pack is a **from-scratch** architecture + implementation playbook for a Unity-first rebuild of the EvoCryptoSocietySim / Crypto Hive concepts.

**What you get**
- `docs/` — architecture, math, science, governance, council, risk, calibration, go-live.
- `prompts/` — Codex/Cursor prompts to implement sequentially (one-by-one).
- `checklists/` — gate checks after each prompt.
- `anti_drift/` — drift detection + go-live safety documentation.
- `diagrams/` — Mermaid diagrams (paste into GitHub/Obsidian/Markdown viewer with Mermaid).
- `templates/` — council minutes, calibration plan, go-live report.

**Key design constraints**
- Determinism (same seed/config/dataset -> identical results)
- Farms trade; individuals do not (stable trade count)
- Dual equity: sim NAV vs food reserve
- Unity is a client; Python engine is authoritative
- Brokers/venues run in sidecars (Binance + IBKR Gateway)
- Backtest/calibration: Moodix only (no internet retrieval)
- Forward live: Moodix + local LLM with internet + Discord + daily email digest

Start at: `docs/00_INDEX.md` and `prompts/00_PROMPTS_INDEX.md`.
