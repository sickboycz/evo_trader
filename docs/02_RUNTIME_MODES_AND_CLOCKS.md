# 02 Runtime Modes and Clocks

## Runtime modes
1) **Replay (historical forward replay)**  
   - Choose start date; engine streams minute bars forward until “now” or configured end.
   - Can pause, change speed, step, scrub.
   - No internet tools; Moodix only (offline).
2) **Paper Forward (real-time, simulated fills)**  
   - Live market feed; paper orders; full risk gates.
   - Discord + daily email digest allowed (optional).
3) **Live (real money)**  
   - Only enabled when Go-Live gate is GREEN.
   - Uses Binance and/or IBKR sidecars for execution.
   - Kill switch always armed.

## Clock design
- sim_tick: 1 minute steps (authoritative)
- generation_tick: every `generation_minutes` sim steps (default 60)
- council_tick: daily at configured time (e.g., 08:55 local)

## Pause/Resume semantics
Pause freezes sim time and broker execution.  
Resume restarts from exact state with deterministic ordering.

## Switching Replay → Paper forward
When replay reaches “now”, engine:
- persists state snapshot
- switches market source from replay bars → live feed
- continues from same internal positions (paper)  
**Note:** this requires bar alignment continuity and consistent symbol universe.

## Switching Paper → Live
Only if Go-Live checklist green:
- same state snapshot
- execution router swaps paper broker → real broker adapter
- risk limits may tighten automatically for first N days (“live ramp”)
