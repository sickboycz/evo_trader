from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BrokerOrder:
    symbol: str
    qty: float
    side: str


class BrokerAdapter:
    """Abstract broker interface used by execution router."""

    def connect(self) -> None:  # pragma: no cover - interface method
        raise NotImplementedError

    def disconnect(self) -> None:  # pragma: no cover - interface method
        raise NotImplementedError

    def submit_order(self, order: BrokerOrder) -> str:  # pragma: no cover - interface method
        raise NotImplementedError

    def reconcile_positions(self) -> dict[str, float]:  # pragma: no cover - interface method
        raise NotImplementedError
