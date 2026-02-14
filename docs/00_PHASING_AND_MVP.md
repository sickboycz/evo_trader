# 00 Phasing Plan (Addressing Assessment Concerns)
Version: 1.0.0

This document is a direct response to the key feasibility concerns raised in the **Project Assessment Report (Feb 14, 2026)**:
- scope overload
- LLM autonomy risk
- execution realism gap
- operational complexity
- civ lore drift
- calibration plan gaps
- regulatory/compliance uncertainty

## Guiding rule
**Never build everything at once.** We ship in phases with explicit gates.  
If a phase isn't green, we do not advance.

---

## Phase 0 — Charters & Non‑Negotiables (1–2 weeks)
**Goal:** stop ambiguity before code.

Deliverables:
- Product Charter (who is this for, what is “done”)
- Council Decision Framework (LLM advisory vs bounded vs forbidden)
- Execution Specification (order types, fills, slippage calibration, partial fills)
- Ops & Reliability Manual (health checks, degradation, runbooks)
- Calibration Design Plan (param space, seeds, sampling, schemas)
- Compliance Roadmap (prop tool vs regulated product)

Gate to Phase 1:
- All documents exist, reviewed, and frozen (versioned).

---

## Phase 1 — Core Engine + Single Venue + Basic Operator UI (4–10 weeks)
**Goal:** a deterministic, reproducible trading lab.

Scope (must-have):
- Python deterministic engine (replay + paper)
- Binance **spot** only (single venue)
- Market replay pipeline + dataset versioning
- Execution model v1 (market + limit basic)
- Risk rails v1 (max DD, max daily loss, max turnover)
- Event sourcing + contracts + validation
- Minimal UI (Unity can be used here, but keep it utilitarian first):
  - run control: play/pause/speed/step
  - NAV/Food/DD/vol charts
  - sidecar health panel
  - event timeline

Explicitly out of scope:
- IBKR
- LLM governance automation (advisory only; no binding changes)
- federation/union (optional)
- fancy 3D civ visualization (optional)

Phase 1 success criteria:
- Replay → Paper transition works reliably.
- Runs are reproducible (same seed/config/dataset = identical outcomes).
- Stable trade count via farm-only trading + budgets.

---

## Phase 2 — Calibration Lab + Portfolio Sophistication (6–12 weeks)
**Goal:** realism and robustness.

Add:
- multi-seed calibration harness (>=30 seeds per param point)
- drift metrics + go-live scoring
- allocators: HRP + CVaR constraints
- slippage calibration vs paper/live fills (still paper-first)
- better execution types (post-only, IOC) *if supported*

Gate:
- calibration summary produces recommended defaults + sensitivity.
- stress tests show controlled degradation.
- drift system produces “paper-only” decisions when mismatch occurs.

---

## Phase 3 — Council + RAG + Email/News/Discord (Advisory → Bounded) (6–12 weeks)
**Goal:** governance that is safe and auditable.

Add:
- Council advisory summaries (daily)
- Email digest ingestion (daily) to RAG store
- Forward-only: local LLM with internet for news
- Discord CouncilBot (forward-only) for visibility and operator actions

Guardrail:
- Council remains **advisory-only** at first.
- Bounded parameter suggestions require **human approval**.

Gate:
- council decisions are logged, bounded, reproducible, and explainable.

---

## Phase 4 — Full Civ Front-End (Unity “strategy game” polish) (ongoing)
**Goal:** the beautiful world.

Add:
- deep settlement visuals
- buildings/desks UI
- social graphs/clusters
- replay cinematic view
- advanced automation projects and era mechanics

This phase should never block Phase 1–3 correctness.

---

## Why this works
- Delivers early working system (engine + replay/paper) without drowning.
- Makes LLM safe by design (advisory -> bounded -> never fully autonomous).
- Ensures civ hierarchy is economically grounded (cashflows + constraints).
- Builds reliability discipline from day one (monitoring, runbooks, health checks).
