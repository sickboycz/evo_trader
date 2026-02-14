# Prompt 08 — Council engine + RAG (offline first)

Implement:
- daily council meeting logic and minutes artifact
- RAG over internal library (prior runs, stored papers, past minutes)
- bounded policy updates (inertia penalty)
- forecast stub (“market weather”)

Constraint:
- backtest/calibration mode uses Moodix only (no internet)

Deliver:
- `engine_py/council/council.py`
- `engine_py/council/rag_store.py`
- smoke test emits COUNCIL_MEETING and COUNCIL_DECISION events
