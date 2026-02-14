from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import random
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any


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


def build_ws_uri(base_url: str, symbol: str, interval: str) -> str:
    stream = f"{symbol.lower()}@kline_{interval}"
    base = base_url.strip()
    if "{stream}" in base:
        return base.format(stream=stream)
    if base.endswith("/"):
        return f"{base}{stream}"
    return f"{base}/{stream}"


def parse_binance_ws_payload(payload: dict[str, Any], symbol: str, interval: str) -> RuntimeBar | None:
    # Supports both direct and combined stream envelopes.
    data = payload.get("data", payload)
    kline = data.get("k") if isinstance(data, dict) else None
    if not isinstance(kline, dict):
        return None

    try:
        ts_ms = int(kline["t"])
        ts = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        return RuntimeBar(
            symbol=str(kline.get("s", symbol)),
            interval=str(kline.get("i", interval)),
            ts=ts,
            open=float(kline["o"]),
            high=float(kline["h"]),
            low=float(kline["l"]),
            close=float(kline["c"]),
            volume=float(kline["v"]),
            is_gap=False,
        )
    except (KeyError, ValueError, TypeError):
        return None


class BinanceWSStream:
    def __init__(
        self,
        symbol: str,
        interval: str,
        ws_base_url: str,
        reconnect_delay_sec: float = 1.0,
        queue_size: int = 256,
    ) -> None:
        self.symbol = symbol
        self.interval = interval
        self.ws_uri = build_ws_uri(ws_base_url, symbol=symbol, interval=interval)
        self.reconnect_delay_sec = reconnect_delay_sec
        self._queue: deque[RuntimeBar] = deque(maxlen=queue_size)
        self._latest: RuntimeBar | None = None
        self._errors: deque[str] = deque(maxlen=32)
        self._lock = threading.Lock()
        self._started = False

    def ingest_payload(self, payload: dict[str, Any]) -> None:
        bar = parse_binance_ws_payload(payload, symbol=self.symbol, interval=self.interval)
        if bar is None:
            return
        with self._lock:
            self._latest = bar
            self._queue.append(bar)

    def status(self) -> dict:
        with self._lock:
            return {
                "started": self._started,
                "ws_uri": self.ws_uri,
                "queue_depth": len(self._queue),
                "latest_ts": self._latest.ts if self._latest else None,
                "errors": list(self._errors),
            }

    def next_bar(self) -> RuntimeBar:
        with self._lock:
            if self._queue:
                return self._queue.popleft()
            if self._latest is not None:
                return self._latest
        raise ValueError("no websocket bars available yet")

    async def _run_ws_forever(self) -> None:
        try:
            import websockets
        except Exception as exc:  # pragma: no cover - exercised in runtime only
            self._errors.append(f"websockets import error: {exc}")
            return

        while True:
            try:
                async with websockets.connect(self.ws_uri, ping_interval=20, ping_timeout=20) as ws:
                    self._started = True
                    async for raw in ws:
                        try:
                            payload = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        self.ingest_payload(payload)
            except Exception as exc:  # pragma: no cover - runtime reconnect path
                with self._lock:
                    self._errors.append(str(exc))
                await asyncio.sleep(self.reconnect_delay_sec)

    def start_background(self) -> None:
        def runner() -> None:
            asyncio.run(self._run_ws_forever())

        thread = threading.Thread(target=runner, daemon=True)
        thread.start()


async def fetch_ws_bars_once(ws_uri: str, symbol: str, interval: str, limit: int, timeout_sec: float) -> list[RuntimeBar]:
    import websockets

    bars: list[RuntimeBar] = []
    async with websockets.connect(ws_uri, ping_interval=20, ping_timeout=20) as ws:
        started = time.time()
        while len(bars) < limit:
            remaining = timeout_sec - (time.time() - started)
            if remaining <= 0:
                raise TimeoutError("timeout waiting for websocket bars")
            raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
            payload = json.loads(raw)
            bar = parse_binance_ws_payload(payload, symbol=symbol, interval=interval)
            if bar is not None:
                bars.append(bar)
    return bars


def make_stream(args):
    if args.mode == "replay":
        if not args.from_csv:
            raise ValueError("--from-csv is required when --mode replay")
        bars = load_bars_from_csv(Path(args.from_csv), symbol=args.symbol, interval=args.interval)
        return ReplayBarStream(bars)

    if args.mode == "ws":
        ws_base_url = args.ws_base_url or os.environ.get("BINANCE_WS_BASE_URL", "wss://stream.binance.com:9443/ws")
        return BinanceWSStream(
            symbol=args.symbol,
            interval=args.interval,
            ws_base_url=ws_base_url,
            reconnect_delay_sec=args.ws_reconnect_sec,
        )

    return SyntheticBarStream(
        symbol=args.symbol,
        interval=args.interval,
        seed=args.seed,
        start_ts=parse_start_ts(args.start_ts),
        start_price=args.start_price,
    )


def serve_stream(host: str, port: int, stream) -> None:
    if isinstance(stream, BinanceWSStream):
        stream.start_background()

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
                self._send_json(200, {"status": "ok", "service": "binance", "mode": getattr(stream, "__class__").__name__})
                return
            if self.path == "/status" and isinstance(stream, BinanceWSStream):
                self._send_json(200, stream.status())
                return
            if self.path == "/next_bar":
                try:
                    bar = stream.next_bar().to_dict()
                    self._send_json(200, bar)
                except Exception as exc:
                    self._send_json(503, {"error": "bar_unavailable", "detail": str(exc)})
                return
            self._send_json(404, {"error": "not_found"})

    server = HTTPServer((host, port), Handler)
    print(f"binance_stream_listening=http://{host}:{port}")
    server.serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser(description="Binance sidecar runtime stream")
    parser.add_argument("--mode", default="synthetic", choices=["synthetic", "replay", "ws"])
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
    parser.add_argument("--ws-base-url", default="")
    parser.add_argument("--ws-reconnect-sec", type=float, default=1.0)
    parser.add_argument("--ws-timeout-sec", type=float, default=12.0)
    args = parser.parse_args()

    stream = make_stream(args)

    if args.serve:
        serve_stream(args.host, args.port, stream)
        return 0

    if isinstance(stream, BinanceWSStream):
        bars = asyncio.run(
            fetch_ws_bars_once(
                ws_uri=stream.ws_uri,
                symbol=args.symbol,
                interval=args.interval,
                limit=max(1, args.limit),
                timeout_sec=args.ws_timeout_sec,
            )
        )
        for bar in bars:
            print(json.dumps(bar.to_dict(), sort_keys=True))
        return 0

    for _ in range(max(1, args.limit)):
        print(json.dumps(stream.next_bar().to_dict(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
