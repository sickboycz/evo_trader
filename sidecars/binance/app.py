from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


@dataclass(frozen=True)
class RuntimeBar:
    symbol: str
    interval: str
    ts: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    is_gap: bool

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "interval": self.interval,
            "ts": self.ts,
            "open": round(self.open, 6),
            "high": round(self.high, 6),
            "low": round(self.low, 6),
            "close": round(self.close, 6),
            "volume": round(self.volume, 6),
            "is_gap": self.is_gap,
        }


class SyntheticBarStream:
    def __init__(self, symbol: str, interval: str, seed: int, start_ts: datetime, start_price: float) -> None:
        self.symbol = symbol
        self.interval = interval
        self.rng = random.Random(seed)
        self.current_ts = start_ts
        self.current_price = start_price

    def next_bar(self) -> RuntimeBar:
        drift = self.rng.uniform(-0.002, 0.002)
        shock = self.rng.uniform(-0.001, 0.001)
        open_price = self.current_price
        close_price = max(1e-6, open_price * (1.0 + drift + shock))
        high = max(open_price, close_price) * (1.0 + self.rng.uniform(0.0, 0.0015))
        low = min(open_price, close_price) * (1.0 - self.rng.uniform(0.0, 0.0015))
        volume = 5.0 + self.rng.uniform(0.0, 25.0)

        bar = RuntimeBar(
            symbol=self.symbol,
            interval=self.interval,
            ts=self.current_ts.isoformat().replace("+00:00", "Z"),
            open=open_price,
            high=high,
            low=low,
            close=close_price,
            volume=volume,
            is_gap=False,
        )
        self.current_ts += timedelta(minutes=1)
        self.current_price = close_price
        return bar


class ReplayBarStream:
    def __init__(self, bars: list[RuntimeBar]) -> None:
        self.bars = bars
        self.idx = 0

    def next_bar(self) -> RuntimeBar:
        if not self.bars:
            raise ValueError("no replay bars loaded")
        if self.idx >= len(self.bars):
            self.idx = 0
        bar = self.bars[self.idx]
        self.idx += 1
        return bar


def parse_start_ts(raw: str) -> datetime:
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)


def load_bars_from_csv(path: Path, symbol: str, interval: str) -> list[RuntimeBar]:
    bars: list[RuntimeBar] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            bars.append(
                RuntimeBar(
                    symbol=symbol,
                    interval=interval,
                    ts=row["ts"],
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                    is_gap=str(row.get("is_gap", "false")).lower() == "true",
                )
            )
    return bars


def make_stream(args) -> SyntheticBarStream | ReplayBarStream:
    if args.from_csv:
        bars = load_bars_from_csv(Path(args.from_csv), symbol=args.symbol, interval=args.interval)
        return ReplayBarStream(bars)
    return SyntheticBarStream(
        symbol=args.symbol,
        interval=args.interval,
        seed=args.seed,
        start_ts=parse_start_ts(args.start_ts),
        start_price=args.start_price,
    )


def serve_stream(host: str, port: int, stream: SyntheticBarStream | ReplayBarStream) -> None:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send_json(200, {"status": "ok", "service": "binance"})
                return
            if self.path == "/next_bar":
                bar = stream.next_bar().to_dict()
                self._send_json(200, bar)
                return
            self._send_json(404, {"error": "not_found"})

    server = HTTPServer((host, port), Handler)
    print(f"binance_stream_listening=http://{host}:{port}")
    server.serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser(description="Binance sidecar runtime stream")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="1m")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--start-ts", default="2026-01-01T00:00:00Z")
    parser.add_argument("--start-price", type=float, default=40000.0)
    parser.add_argument("--from-csv")
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8011)
    args = parser.parse_args()

    stream = make_stream(args)
    if args.serve:
        serve_stream(args.host, args.port, stream)
        return 0

    for _ in range(max(1, args.limit)):
        print(json.dumps(stream.next_bar().to_dict(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
