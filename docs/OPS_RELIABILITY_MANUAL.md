# Ops & Reliability Manual (SRE discipline)
Version: 1.0.0

## Purpose
A multi-process system fails in weird ways. This manual defines:
- health checks
- graceful degradation
- auto-recovery
- monitoring
- runbooks

---

## Components to monitor
- Engine (heartbeat, tick lag, queue depth, memory)
- Storage (disk usage, write latency)
- Binance sidecar (WS latency, public REST error rate, last bar age)
- IBKR sidecar (pacing, reconnects, last ack)
- LLM providers (latency, failures)
- Email ingest (last success timestamp)
- Discord bot (connected status, rate remaining)

---

## Central health monitor
A supervisor polls all health endpoints every 30s and emits:
- HEALTH_OK
- HEALTH_WARN
- HEALTH_CRIT events
And pushes alerts (email/discord).

---

## Graceful degradation rules
If Binance market data sidecar unhealthy:
- freeze local paper execution (`paper_execution_enabled=false`)
- keep simulation loop alive
- emit DATA_STALE once per incident and DATA_RECOVERED on recovery
If Binance feed is DEGRADED (not stale):
- keep stepping enabled
- enable degraded risk clamp in paper execution:
  - exposure cap = `DEGRADED_EXPOSURE_CAP` (default 0.25)
  - trade budget factor = `DEGRADED_TRADE_BUDGET_FACTOR` (default 0.5)
- emit DATA_DEGRADED once per incident and DATA_HEALTHY on return to HEALTHY
If feed is HEALTHY/DEGRADED but strategy churn rises:
- farms-only gates enforce stable trade count by construction:
  - daily budgets per farm
  - hysteresis + confirmation windows
  - min-hold + cooldown anti-flip rails
  - `trade_count == FARM_FILL count` invariant
If Venture risk sandbox breaches DD/vol rails:
- trigger `VENTURE_QUARANTINED`
- clamp venture allocation toward `VENTURE_QUARANTINE_WEIGHT`
- keep quarantine active for `VENTURE_QUARANTINE_GENS` generation ticks
- emit `VENTURE_UNQUARANTINED` once release conditions are met
If Binance sidecar instance restarts:
- detect via `instance_id` change from `/status`
- increment restart counter and emit SIDECAR_RESTARTED once per restart
If broker sidecar unhealthy:
- keep broker execution disabled (broker path is out of scope in this cycle)
If email digest missing:
- proceed with council but show warning
If LLM unavailable:
- council runs with cached summary and disables bounded suggestions

---

## Auto-recovery
- Sidecars restart up to N times with exponential backoff
- Engine snapshots state periodically for restart
- If repeated failure -> freeze trading and require operator

---

## Monitoring dashboard
Minimum:
- NAV/Food/DD
- sidecar latencies (p50/p95/p99)
- error rates
- data freshness age
- disk usage and event write throughput
- trades/day (state + per farm)
- farm budget remaining (CORE_BTC / ADAPTIVE / VENTURE)
- venture quarantine active flag + generations remaining

---

## Runbooks
- Broker API outage
- Data feed lag
- Orphaned order / reconciliation mismatch
- Engine memory leak or stall
- Disk full
- LLM hangs

## Policy (Current Cycle)
- `VENUE_MODE=market_data_only`
- `EXECUTION_MODE=local_paper`
- `BINANCE_MARKETDATA_ONLY=1`
- `LIVE_TRADING_ENABLED=0`
- Binance private endpoints and order placement are disabled by policy.
