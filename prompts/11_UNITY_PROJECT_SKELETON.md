# Prompt 11 — Unity project skeleton (viewer + operator console)

Create Unity project skeleton:
- Scenes: Boot, World, Council, RunBrowser
- Script folders: Networking, Presenters, UI, WorldRender, Charts
- DataSource interface with fallback:
  - ApiDataSource (engine)
  - LocalReplayDataSource (artifacts)
- Headless render smoke test (capture screenshot)

Deliver:
- `/unity_client` minimal working build for loading a dummy replay.
