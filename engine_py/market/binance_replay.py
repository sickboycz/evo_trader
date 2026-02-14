from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


@dataclass(frozen=True)
class KlineBar:
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    is_gap: bool = False


def cache_file_path(cache_root: Path, symbol: str, interval: str, date_ym: str) -> Path:
    return cache_root / symbol.upper() / interval / f"{date_ym}.csv"


def load_klines_csv(path: Path) -> list[KlineBar]:
    bars: list[KlineBar] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            ts = datetime.fromisoformat(row["ts"].replace("Z", "+00:00")).astimezone(timezone.utc)
            bars.append(
                KlineBar(
                    ts=ts,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                    is_gap=False,
                )
            )
    bars.sort(key=lambda b: b.ts)
    return bars


def align_1m_bars(bars: list[KlineBar]) -> list[KlineBar]:
    if not bars:
        return []

    lookup = {bar.ts: bar for bar in bars}
    aligned: list[KlineBar] = []
    current = bars[0].ts
    end = bars[-1].ts

    while current <= end:
        bar = lookup.get(current)
        if bar is None:
            aligned.append(KlineBar(ts=current, open=0.0, high=0.0, low=0.0, close=0.0, volume=0.0, is_gap=True))
        else:
            aligned.append(bar)
        current += timedelta(minutes=1)

    return aligned


def apply_universe_filter(symbols: list[str], available_symbols: set[str], top_k: int) -> list[str]:
    filtered = [symbol for symbol in symbols if symbol in available_symbols]
    return filtered[:top_k]


class BinanceReplayStream:
    def __init__(self, bars: list[KlineBar]) -> None:
        self._bars = align_1m_bars(bars)

    def __iter__(self):
        return iter(self._bars)
