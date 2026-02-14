# 01 Architecture Overview (Unity + Python sidecars)

## Goals
- Unity-first, strategy-game visualization.
- Python authoritative engine (deterministic, reproducible).
- Sidecar architecture for market IO and brokers (Binance + IBKR Gateway).
- Council + RAG + macro/news digest for governance decisions.
- Calibration harness for realism.
- Go-live gate with drift detection and risk controls.

## High-level diagram

```mermaid
flowchart LR
  subgraph Unity[Unity Client]
    U1[World View
(Map + settlements + borders)]
    U2[Charts HUD
(NAV, Food, DD, risk)]
    U3[Inspector Panels
(State / City / Farm / Desk / Family)]
    U4[Operator Console
(Pause/Play/Speed/Run modes)]
    U5[Council UI
(Agenda, Minutes, Decisions)]
  end

  subgraph Engine[Python Authoritative Engine]
    E1[SimCore
Deterministic tick engine]
    E2[CivCore
Family→Village→Town→City→State→Federation→Union]
    E3[Farms & Router
Stable trade budgets]
    E4[Risk Engine
limits + metrics]
    E5[Council Engine
RAG + decisions]
    E6[Artifacts
Frames/Events/Metrics + hash chain]
  end

  subgraph Sidecars[Sidecars]
    B1[Binance Sidecar
WS + REST + execution (paper/live)]
    I1[IBKR Sidecar
Gateway/TWS + execution (paper/live)]
    N1[News/Macro Sidecar
calendar + rss + digest]
    M1[Moodix LLM
(backtest offline)]
    L1[Local LLM + internet
(forward only)]
    D1[Discord Bot Sidecar
(forward only)]
    X1[Email Ingest Sidecar
(daily digest)]
  end

  Unity <--> |gRPC/HTTP| Engine
  Engine <--> |protobuf| Sidecars
  Engine <--> |market data, fills| B1
  Engine <--> |orders, fills| I1
  Engine <--> |digest| X1
  Engine <--> |news/calendar| N1
  Engine <--> |council prompts| M1
  Engine <--> |council tools| L1
  Engine <--> |chat| D1
```

## Key principle: “Three clocks”
- **sim_tick**: authoritative deterministic step (e.g., 1 minute bars)
- **exec_tick**: broker pacing cadence (seconds)
- **render_tick**: Unity FPS

Unity never drives sim time. Unity requests “advance” or “pause” via control plane.

## Determinism rules
- All random decisions use named RNG streams with explicit seeds.
- No UUID for entity IDs in deterministic paths; use counter-based IDs.
- Stable iteration order for all collections.
- Bar alignment rules frozen and recorded in run_meta.

## Outputs
- Chunked replay frames, events, metrics
- Manifest with feature flags and schema versions
- Validation report
- Hash chain for forensic integrity
