from __future__ import annotations

import argparse
import asyncio
import csv
import json
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from engine_py.feed_quality import FeedQualityConfig, classify_feed_quality
from engine_py.policy.symbols import parse_symbol_list, validate_btc_stable_symbol, validate_stable_symbol_with_allowlist
from sidecars.binance.client import BinanceRestClient
from sidecars.binance.config import BinanceConfig, from_env
from sidecars.redact import redact_mapping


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
        import random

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


@dataclass
class WsLivenessConfig:
    stale_s: float = 15.0
    gap_tolerance_s: float = 70.0
    gap_hard_count_5m: int = 3


class WsLivenessTracker:
    def __init__(self, interval: str, config: WsLivenessConfig) -> None:
        self.interval = interval
        self.config = config
        self.last_message_ts: float | None = None
        self.last_kline_close_ts: float | None = None
        self.bars_received_total = 0
        self.bars_received_5m = 0
        self.parse_errors_total = 0
        self.reconnects_total = 0
        self.gaps_detected_total = 0
        self._bar_ts_5m: deque[float] = deque(maxlen=6000)
        self._gap_ts_5m: deque[float] = deque(maxlen=200)
        self._down = True

    @staticmethod
    def interval_seconds(interval: str) -> int:
        if interval.endswith("m"):
            return int(interval[:-1]) * 60
        if interval.endswith("h"):
            return int(interval[:-1]) * 3600
        return 60

    def mark_connected(self) -> None:
        self._down = False

    def mark_down(self) -> None:
        self._down = True

    def mark_reconnect(self) -> None:
        self.reconnects_total += 1

    def mark_parse_error(self) -> None:
        self.parse_errors_total += 1
        self.last_message_ts = time.time()

    def on_bar(self, close_ts_ms: int | None, is_closed: bool) -> None:
        now = time.time()
        self.last_message_ts = now
        self.bars_received_total += 1
        self._bar_ts_5m.append(now)
        self._prune_windows(now)

        if is_closed and close_ts_ms is not None:
            close_ts = close_ts_ms / 1000.0
            if self.last_kline_close_ts is not None:
                expected = self.interval_seconds(self.interval)
                jump = close_ts - self.last_kline_close_ts
                if jump > expected + self.config.gap_tolerance_s:
                    self.gaps_detected_total += 1
                    self._gap_ts_5m.append(now)
            self.last_kline_close_ts = close_ts

    def _prune_windows(self, now: float) -> None:
        threshold = now - 300.0
        while self._bar_ts_5m and self._bar_ts_5m[0] < threshold:
            self._bar_ts_5m.popleft()
        while self._gap_ts_5m and self._gap_ts_5m[0] < threshold:
            self._gap_ts_5m.popleft()
        self.bars_received_5m = len(self._bar_ts_5m)

    def staleness_s(self) -> float:
        if self.last_message_ts is None:
            return 1e9
        return max(0.0, time.time() - self.last_message_ts)

    def ws_state(self) -> str:
        stale = self.staleness_s()
        gap_recent = len(self._gap_ts_5m)
        return classify_feed_quality(
            stale,
            gap_recent,
            down=self._down,
            config=FeedQualityConfig(
                stale_s=self.config.stale_s,
                gap_hard_count_5m=self.config.gap_hard_count_5m,
            ),
        )

    def snapshot(self) -> dict[str, Any]:
        stale = self.staleness_s()
        gaps_5m = len(self._gap_ts_5m)
        feed_quality_state = self.ws_state()
        last_close = None
        if self.last_kline_close_ts is not None:
            last_close = datetime.fromtimestamp(self.last_kline_close_ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        return {
            "ws_state": feed_quality_state,
            "feed_quality_state": feed_quality_state,
            "staleness_s": round(stale, 3) if stale < 1e8 else None,
            "last_message_ts": self.last_message_ts,
            "last_kline_close_ts": last_close,
            "bars_received_total": self.bars_received_total,
            "bars_received_5m": self.bars_received_5m,
            "gaps_detected_5m": gaps_5m,
            "parse_errors_total": self.parse_errors_total,
            "reconnects_total": self.reconnects_total,
            "gaps_detected_total": self.gaps_detected_total,
            "interval": self.interval,
        }


def parse_start_ts(raw: str) -> datetime:
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _new_instance_id() -> str:
    return f"binance-{uuid.uuid4().hex[:8]}"


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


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
    parsed = parse_binance_ws_payload_details(payload, symbol, interval)
    return parsed["bar"] if parsed is not None else None


def parse_binance_ws_payload_details(payload: dict[str, Any], symbol: str, interval: str) -> dict[str, Any] | None:
    data = payload.get("data", payload)
    kline = data.get("k") if isinstance(data, dict) else None
    if not isinstance(kline, dict):
        return None

    try:
        ts_ms = int(kline["t"])
        close_ts_ms = int(kline.get("T", ts_ms))
        is_closed = _parse_bool(kline.get("x", False))
        ts = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        bar = RuntimeBar(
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
        return {"bar": bar, "is_closed": is_closed, "close_ts_ms": close_ts_ms}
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
        stale_s: float = 15.0,
        gap_tolerance_s: float = 70.0,
    ) -> None:
        self.symbol = symbol
        self.interval = interval
        self.instance_id = _new_instance_id()
        self.started_at_ts = _utc_now_iso()
        self.ws_uri = build_ws_uri(ws_base_url, symbol=symbol, interval=interval)
        self.reconnect_delay_sec = reconnect_delay_sec
        self._queue: deque[RuntimeBar] = deque(maxlen=queue_size)
        self._latest: RuntimeBar | None = None
        self._errors: deque[str] = deque(maxlen=32)
        self._status_seq = 0
        self._last_status_emit_ts: float | None = None
        self._lock = threading.Lock()
        self._started = False
        self.liveness = WsLivenessTracker(interval=interval, config=WsLivenessConfig(stale_s=stale_s, gap_tolerance_s=gap_tolerance_s))

    def ingest_payload(self, payload: dict[str, Any]) -> None:
        parsed = parse_binance_ws_payload_details(payload, symbol=self.symbol, interval=self.interval)
        if parsed is None:
            self.liveness.mark_parse_error()
            return

        bar = parsed["bar"]
        is_closed = bool(parsed["is_closed"])
        close_ts_ms = int(parsed["close_ts_ms"])
        with self._lock:
            self._latest = bar
            self._queue.append(bar)
            self.liveness.on_bar(close_ts_ms=close_ts_ms, is_closed=is_closed)

    def status(self) -> dict[str, Any]:
        with self._lock:
            self._status_seq += 1
            self._last_status_emit_ts = time.time()
            base = {
                "instance_id": self.instance_id,
                "started_at_ts": self.started_at_ts,
                "status_seq": self._status_seq,
                "last_status_emit_ts": self._last_status_emit_ts,
                "started": self._started,
                "ws_uri": self.ws_uri,
                "queue_depth": len(self._queue),
                "latest_ts": self._latest.ts if self._latest else None,
                "errors": list(self._errors),
            }
            base.update(self.liveness.snapshot())
            return base

    def next_bar(self) -> RuntimeBar:
        with self._lock:
            if self._queue:
                return self._queue.popleft()
            if self._latest is not None:
                return self._latest
        raise ValueError("no websocket bars available yet")

    async def _run_ws_forever(self) -> None:
        import websockets

        while True:
            try:
                async with websockets.connect(self.ws_uri, ping_interval=20, ping_timeout=20) as ws:
                    self._started = True
                    self.liveness.mark_connected()
                    async for raw in ws:
                        try:
                            payload = json.loads(raw)
                        except json.JSONDecodeError:
                            self.liveness.mark_parse_error()
                            continue
                        self.ingest_payload(payload)
            except Exception as exc:  # pragma: no cover
                with self._lock:
                    self._errors.append(str(exc))
                    self.liveness.mark_reconnect()
                    self.liveness.mark_down()
                await asyncio.sleep(self.reconnect_delay_sec)

    def start_background(self) -> None:
        def runner() -> None:
            asyncio.run(self._run_ws_forever())

        thread = threading.Thread(target=runner, daemon=True)
        thread.start()


async def fetch_ws_bars_once(ws_uri: str, symbol: str, interval: str, limit: int, timeout_sec: float) -> list[dict[str, Any]]:
    import websockets

    parsed_bars: list[dict[str, Any]] = []
    async with websockets.connect(ws_uri, ping_interval=20, ping_timeout=20) as ws:
        started = time.time()
        while len(parsed_bars) < limit:
            remaining = timeout_sec - (time.time() - started)
            if remaining <= 0:
                raise TimeoutError("timeout waiting for websocket bars")
            raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
            payload = json.loads(raw)
            parsed = parse_binance_ws_payload_details(payload, symbol=symbol, interval=interval)
            if parsed is not None:
                parsed_bars.append(parsed)
    return parsed_bars


def make_stream(args, config: BinanceConfig):
    if args.mode == "replay":
        if not args.from_csv:
            raise ValueError("--from-csv is required when --mode replay")
        bars = load_bars_from_csv(Path(args.from_csv), symbol=args.symbol, interval=args.interval)
        return ReplayBarStream(bars)

    if args.mode == "ws":
        ws_base_url = args.ws_base_url or config.ws_base_url
        return BinanceWSStream(
            symbol=args.symbol,
            interval=args.interval,
            ws_base_url=ws_base_url,
            reconnect_delay_sec=args.ws_reconnect_sec,
            stale_s=config.ws_stale_s if args.ws_stale_s is None else args.ws_stale_s,
            gap_tolerance_s=config.ws_gap_tolerance_s if args.ws_gap_tolerance_s is None else args.ws_gap_tolerance_s,
        )

    return SyntheticBarStream(
        symbol=args.symbol,
        interval=args.interval,
        seed=args.seed,
        start_ts=parse_start_ts(args.start_ts),
        start_price=args.start_price,
    )


def serve_stream(host: str, port: int, stream, config: BinanceConfig, symbols_available: list[str]) -> None:
    if isinstance(stream, BinanceWSStream):
        stream.start_background()

    static_instance_id = _new_instance_id()
    static_started_at_ts = _utc_now_iso()
    static_status_seq = {"value": 0}

    def status_payload() -> dict[str, Any]:
        if isinstance(stream, BinanceWSStream):
            payload = stream.status()
            payload["mode"] = "ws"
            payload["policy"] = config.policy
            payload["symbol"] = stream.symbol
            payload["symbols_available"] = list(symbols_available)
            return payload
        static_status_seq["value"] += 1
        now_ts = time.time()
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        return {
            "instance_id": static_instance_id,
            "started_at_ts": static_started_at_ts,
            "status_seq": static_status_seq["value"],
            "last_status_emit_ts": now_ts,
            "mode": "replay" if isinstance(stream, ReplayBarStream) else "synthetic",
            "policy": config.policy,
            "symbol": getattr(stream, "symbol", config.trading_symbol),
            "symbols_available": list(symbols_available),
            "started": True,
            "feed_quality_state": "HEALTHY",
            "ws_state": "HEALTHY",
            "staleness_s": 0.0,
            "last_message_ts": now_ts,
            "last_kline_close_ts": now_iso,
            "bars_received_total": None,
            "bars_received_5m": 1,
            "gaps_detected_5m": 0,
            "parse_errors_total": 0,
            "reconnects_total": 0,
            "gaps_detected_total": 0,
            "latest_ts": None,
        }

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
                mode_name = getattr(stream, "__class__").__name__
                self._send_json(200, {"status": "ok", "service": "binance", "mode": mode_name, "policy": config.policy})
                return
            if self.path == "/status":
                self._send_json(200, status_payload())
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


def run_self_check(args, config: BinanceConfig) -> tuple[int, dict[str, Any]]:
    client = BinanceRestClient(config)
    if config.universe_mode == "btc_only":
        base, quote = validate_btc_stable_symbol(args.symbol, config.stable_quotes)
    else:
        base, quote = validate_stable_symbol_with_allowlist(
            args.symbol,
            stable_quotes=config.stable_quotes,
            base_allowlist=("BTC", "ETH"),
        )
    probe = BinanceWSStream(
        symbol=args.symbol,
        interval=args.interval,
        ws_base_url=args.ws_base_url or config.ws_base_url,
        reconnect_delay_sec=max(0.01, float(getattr(args, "ws_reconnect_sec", 1.0))),
        stale_s=config.ws_stale_s if getattr(args, "ws_stale_s", None) is None else float(args.ws_stale_s),
        gap_tolerance_s=config.ws_gap_tolerance_s
        if getattr(args, "ws_gap_tolerance_s", None) is None
        else float(args.ws_gap_tolerance_s),
    )
    first_status = probe.status()
    second_status = probe.status()

    summary: dict[str, Any] = {
        "mode": args.mode,
        "symbol": args.symbol,
        "symbols_available": [args.symbol],
        "interval": args.interval,
        "instance_id": probe.instance_id,
        "status_seq_probe": {
            "first": first_status.get("status_seq"),
            "second": second_status.get("status_seq"),
            "ok": int(second_status.get("status_seq", 0) or 0) > int(first_status.get("status_seq", 0) or 0),
        },
        "policy": config.policy,
        "trading_pair": {"base": base, "quote": quote},
        "config": redact_mapping(
            {
                "venue_mode": config.venue_mode,
                "execution_mode": config.execution_mode,
                "live_trading_enabled": config.live_trading_enabled,
                "binance_marketdata_only": config.binance_marketdata_only,
                "trading_symbol": config.trading_symbol,
                "stablecoin_quotes": ",".join(config.stable_quotes),
                "api_base_url": config.api_base_url,
                "ws_base_url": args.ws_base_url or config.ws_base_url,
            }
        ),
        "checks": {
            "config": {"ok": True, "detail": "loaded"},
            "rest_time": {"ok": False, "detail": ""},
            "rest_exchange_info": {"ok": False, "detail": ""},
            "ws_message": {"ok": False, "detail": ""},
            "ws_closed_kline": {"ok": False, "detail": "not_observed"},
            "status_seq": {
                "ok": int(second_status.get("status_seq", 0) or 0) > int(first_status.get("status_seq", 0) or 0),
                "detail": f"{first_status.get('status_seq')}->{second_status.get('status_seq')}",
            },
        },
    }

    if not str(args.ws_base_url or config.ws_base_url).startswith("ws"):
        summary["checks"]["config"] = {"ok": False, "detail": "BINANCE_WS_BASE_URL must start with ws:// or wss://"}

    try:
        payload = client.get_server_time()
        summary["checks"]["rest_time"] = {"ok": "serverTime" in payload, "detail": "ok"}
    except Exception as exc:
        summary["checks"]["rest_time"] = {"ok": False, "detail": str(exc)}

    try:
        payload = client.get_exchange_info()
        ok = isinstance(payload, dict) and "symbols" in payload
        summary["checks"]["rest_exchange_info"] = {"ok": ok, "detail": "ok" if ok else "missing_symbols"}
    except Exception as exc:
        summary["checks"]["rest_exchange_info"] = {"ok": False, "detail": str(exc)}

    ws_base = args.ws_base_url or config.ws_base_url
    ws_uri = build_ws_uri(ws_base, symbol=args.symbol, interval=args.interval)
    try:
        parsed = asyncio.run(
            fetch_ws_bars_once(
                ws_uri=ws_uri,
                symbol=args.symbol,
                interval=args.interval,
                limit=max(1, args.limit),
                timeout_sec=args.ws_timeout_sec,
            )
        )
        summary["checks"]["ws_message"] = {"ok": len(parsed) > 0, "detail": f"bars={len(parsed)}"}
        summary["checks"]["ws_closed_kline"] = {
            "ok": any(bool(item.get("is_closed", False)) for item in parsed),
            "detail": "closed_observed" if any(bool(item.get("is_closed", False)) for item in parsed) else "no_closed_kline_yet",
        }
    except Exception as exc:
        summary["checks"]["ws_message"] = {"ok": False, "detail": str(exc)}

    market_data_ready = all(
        bool(summary["checks"][name]["ok"])
        for name in ["config", "rest_time", "rest_exchange_info", "ws_message"]
    )

    if market_data_ready and summary["checks"]["ws_closed_kline"]["ok"]:
        overall = "OK"
    elif market_data_ready:
        overall = "DEGRADED"
    else:
        overall = "FAIL"

    summary["market_data_ready"] = market_data_ready
    summary["trade_ready"] = False
    summary["trade_ready_reason"] = "policy_market_data_only"
    summary["overall"] = overall
    return (0 if market_data_ready else 1), summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Binance sidecar runtime stream")
    parser.add_argument("--mode", default="synthetic", choices=["synthetic", "replay", "ws"])
    parser.add_argument("--symbol", default="")
    parser.add_argument("--symbols", default="")
    parser.add_argument("--interval", default="1m")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--start-ts", default="2026-01-01T00:00:00Z")
    parser.add_argument("--start-price", type=float, default=40000.0)
    parser.add_argument("--from-csv")
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8011)
    parser.add_argument("--ws-base-url", default="")
    parser.add_argument("--ws-reconnect-sec", type=float, default=1.0)
    parser.add_argument("--ws-timeout-sec", type=float, default=12.0)
    parser.add_argument("--ws-stale-s", type=float)
    parser.add_argument("--ws-gap-tolerance-s", type=float)
    parser.add_argument("--env-file", default="config/runtime.env")
    args = parser.parse_args()

    config = from_env(args.env_file)
    explicit_symbols = parse_symbol_list(
        args.symbols,
        stable_quotes=config.stable_quotes,
        base_allowlist=("BTC", "ETH"),
    )
    if config.universe_mode == "btc_only":
        selected_symbol = args.symbol.strip().upper() or config.trading_symbol
        validate_btc_stable_symbol(selected_symbol, config.stable_quotes)
        symbols_available = [selected_symbol]
    else:
        selected_symbol = args.symbol.strip().upper() or config.trading_symbol
        validate_stable_symbol_with_allowlist(
            selected_symbol,
            stable_quotes=config.stable_quotes,
            base_allowlist=("BTC", "ETH"),
        )
        symbols_available = list(explicit_symbols) if explicit_symbols else [selected_symbol]
    symbols_available = symbols_available[: max(1, int(config.max_symbols))]
    args.symbol = symbols_available[0]

    if args.self_check:
        code, summary = run_self_check(args, config)
        print(json.dumps(summary, sort_keys=True))
        return code

    stream = make_stream(args, config)

    if args.serve:
        serve_stream(args.host, args.port, stream, config, symbols_available)
        return 0

    if isinstance(stream, BinanceWSStream):
        parsed = asyncio.run(
            fetch_ws_bars_once(
                ws_uri=stream.ws_uri,
                symbol=args.symbol,
                interval=args.interval,
                limit=max(1, args.limit),
                timeout_sec=args.ws_timeout_sec,
            )
        )
        for item in parsed:
            print(json.dumps(item["bar"].to_dict(), sort_keys=True))
        return 0

    for _ in range(max(1, args.limit)):
        print(json.dumps(stream.next_bar().to_dict(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
