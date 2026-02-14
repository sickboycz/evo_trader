from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BinanceConfig:
    api_key: str
    api_secret: str
    api_base_url: str
    ws_base_url: str
    recv_window_ms: int
    timeout_sec: float
    max_retries: int
    backoff_base_sec: float
    ws_stale_s: float
    ws_gap_tolerance_s: float

    @property
    def has_api_credentials(self) -> bool:
        return bool(self.api_key and self.api_secret)


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key and key not in os.environ:
            os.environ[key] = value


def from_env(env_file: str = "config/runtime.env") -> BinanceConfig:
    load_env_file(Path(env_file))
    return BinanceConfig(
        api_key=os.environ.get("BINANCE_API_KEY", "").strip(),
        api_secret=os.environ.get("BINANCE_API_SECRET", "").strip(),
        api_base_url=os.environ.get("BINANCE_API_BASE_URL", "https://api.binance.com").strip().rstrip("/"),
        ws_base_url=os.environ.get("BINANCE_WS_BASE_URL", "wss://stream.binance.com:9443/ws").strip(),
        recv_window_ms=int(os.environ.get("BINANCE_RECV_WINDOW_MS", "5000")),
        timeout_sec=float(os.environ.get("BINANCE_HTTP_TIMEOUT_SEC", "8")),
        max_retries=int(os.environ.get("BINANCE_HTTP_MAX_RETRIES", "4")),
        backoff_base_sec=float(os.environ.get("BINANCE_HTTP_BACKOFF_BASE_SEC", "0.5")),
        ws_stale_s=float(os.environ.get("WS_STALE_S", "15")),
        ws_gap_tolerance_s=float(os.environ.get("WS_GAP_TOLERANCE_S", "70")),
    )
