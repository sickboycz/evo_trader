# 00 Index

This documentation set is written so you can implement the system **from scratch** in a disciplined way.

## Read order
0) `00_PHASING_AND_MVP.md` (non-negotiable)

1) `PRODUCT_CHARTER.md`
2) `COUNCIL_DECISION_FRAMEWORK.md`
3) `EXECUTION_SPECIFICATION.md`
4) `OPS_RELIABILITY_MANUAL.md`
5) `CALIBRATION_DESIGN_AND_SCHEMA.md`
6) `COMPLIANCE_ROADMAP.md`
7) `01_ARCHITECTURE_OVERVIEW.md`  
8) `02_RUNTIME_MODES_AND_CLOCKS.md`  
3) `03_DATA_CONTRACTS_AND_EVENT_SOURCING.md`  
4) `04_CIV_HIERARCHY_AND_JOBS.md`  
5) `05_AI_DECISION_SYSTEM.md`  
6) `06_PORTFOLIO_ALLOCATION_AND_RISK.md`  
7) `07_COUNCIL_RAG_NEWS_EMAIL_DISCORD.md`  
8) `08_CALIBRATION_PROTOCOL.md`  
9) `09_GO_LIVE_CHECKLIST_AND_GATES.md`  
10) `10_ANTI_DRIFT.md`  
11) `11_UNITY_VISUAL_SPEC.md`  
12) `12_SECURITY_PRIVACY_AND_AUDIT.md`  
13) `13_TEST_PLAN.md`  
Appendices:
- `APPENDIX_A_MATH.md`
- `APPENDIX_B_REFERENCES.md`

## System summary (one paragraph)
A Python authoritative simulation engine runs a civilization-style evolution model where **profit = food** and **maintenance consumes food**.  
Only a small number of **state-owned farms** trade (stable trade count). The society evolves through Family→Village→Town→City→State→Federation→Union.  
A **Council** meets daily, using RAG over prior runs and curated daily email/news inputs to adjust policies and authorize experiments.  
Unity provides a modern strategy-game viewer and operator console for replay/paper/live modes.  
Brokers and market feeds run as sidecars (Binance + IBKR Gateway).  
A **Go-Live gate** (checklist + drift detection + risk rules) prevents live trading in mismatched regimes.

## Implementation sequencing
Use `prompts/` in order. After each prompt, run the matching checklist from `checklists/` and only proceed when green.


## New (from Assessment Report)
- `RISK_REGISTER.md`
- `00_PHASING_AND_MVP.md`
