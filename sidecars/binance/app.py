from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from sidecars.health import serve_health


def sample_bar(symbol: str = "BTCUSDT") -> dict:
    return {
        "symbol": symbol,
        "interval": "1m",
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "open": 40000.0,
        "high": 40050.0,
        "low": 39980.0,
        "close": 40010.0,
        "volume": 12.34,
        "is_gap": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Binance sidecar placeholder")
    parser.add_argument("--health", action="store_true")
    args = parser.parse_args()

    if args.health:
        serve_health("binance", 8011)
        return 0

    print(json.dumps(sample_bar(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
