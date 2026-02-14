# 11 Unity Visual Spec (Modern Strategy Game UI)

## Visual pillars
- “World map” view showing settlements and borders
- Always-visible HUD: NAV, Food, DD, Vol, Regime, Go-Live status
- Inspector panels with human-readable summaries
- Event timeline with scrub and markers
- Social/knowledge overlay (edges, clusters)
- Council screen (agenda, digest, minutes)

## Scenes
- Boot / Launcher
- World (main simulation)
- Council Chamber (daily meeting UI)
- Run Browser (pick replay runs)

## Map semantics
- Families are particles/icons grouped into villages/towns/cities.
- Cities are hubs: display buildings (Quant Lab, Risk Bureau, Automation Plant).
- Farms are “district buildings” attached to State HQ:
  Core BTC, Adaptive, Venture, ETH unlock indicator.

## Overlays
- Wealth/NAV heat
- Food security heat
- Volatility storm overlay
- Drift warning overlay
- Social edges overlay (thresholded)

## Timeline
- play/pause, speed, step
- markers: crash, policy change, austerity, promotion, go-live changes

## Presenters (no raw JSON)
All UI strings are produced by Presenter classes that translate:
- codes -> plain text
- numeric formatting
- warnings if missing fields
