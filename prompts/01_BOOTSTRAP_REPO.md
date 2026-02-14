# Prompt 01 — Bootstrap repo (Unity + Python + sidecars)

Create a new repo skeleton named `unity-evociv-trader` with:
- `/engine_py` (Python package)
- `/protocol` (protobuf or JSON contract definitions)
- `/sidecars/binance`, `/sidecars/ibkr`, `/sidecars/email`, `/sidecars/discord`, `/sidecars/news`
- `/unity_client` (Unity project placeholder + C# scripts folder)
- `/docs` (copy docs from this pack)
- `/scripts` (smoke scripts)
- `/Makefile` (macOS-friendly)

Requirements:
- Python 3.11+; use `uv` or `venv`.
- Provide `make bootstrap`, `make test`, `make smoke_replay`.

Do NOT implement trading logic yet; only structure + placeholders + minimal health endpoints.
