# Prompt 03 — Python authoritative engine core

Implement deterministic tick engine:
- sim_tick (1m)
- generation_tick (every N minutes)
- daily council tick (virtual day in replay)

Implement:
- deterministic IdGen (no UUID)
- RNG streams
- state snapshot serialization

Deliver:
- `engine_py/core/simcore.py`
- `engine_py/core/state.py`
- unit tests for determinism (same seed -> same snapshot hashes)
