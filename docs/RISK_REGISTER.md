# Risk Register (Assessment -> Mitigations)
Version: 1.0.0

| Risk | Why it matters | Mitigation | Gate |
|---|---|---|---|
| Scope overload | slows everything; reduces quality | strict phasing; Phase 1 MVP only | Phase 1 success criteria met |
| LLM autonomy | hallucination/injection -> losses | decision framework; advisory first; bounded suggestions + human approval | go-live cannot be automated |
| Replay determinism | non-reproducible results = no science | snapshot LLM outputs; no re-query in replay | determinism tests |
| Microstructure realism | backtest untradeable in live | execution spec; slippage calibration vs fills; partial fill model | execution quality metrics |
| Ops complexity | sidecars fail independently | health monitor; degradation; auto-recovery; runbooks | uptime+freshness SLOs |
| Civ lore drift | narrative bloat; unclear mechanics | every level is cashflow+risk; pruning rules | econ invariants tests |
| Calibration black box | “plausible” but undefendable | param space + schema; multi-seed; walk-forward | calibration id pinned |
| Regulatory ambiguity | legal exposure | legal consultation; product charter | classification documented |
