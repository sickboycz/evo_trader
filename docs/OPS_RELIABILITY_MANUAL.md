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
- Binance sidecar (WS latency, REST error rate, last bar age)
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
If broker sidecar unhealthy:
- force paper mode
- arm kill switch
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

---

## Runbooks
- Broker API outage
- Data feed lag
- Orphaned order / reconciliation mismatch
- Engine memory leak or stall
- Disk full
- LLM hangs
