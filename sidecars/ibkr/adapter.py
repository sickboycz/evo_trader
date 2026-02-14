from __future__ import annotations

import argparse
import time
from dataclasses import dataclass

from engine_py.execution.broker import BrokerAdapter, BrokerOrder


@dataclass
class IBKRConfig:
    max_orders_per_second: int = 5
    reconnect_backoff_sec: float = 0.01
    paper: bool = True


class IBKRGatewayAdapter(BrokerAdapter):
    def __init__(self, config: IBKRConfig | None = None) -> None:
        self.config = config or IBKRConfig()
        self.connected = False
        self._recent_order_ts: list[float] = []
        self._positions: dict[str, float] = {}
        self._order_seq = 0
        self._orders: list[dict] = []

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def ensure_connection(self) -> None:
        if not self.connected:
            time.sleep(self.config.reconnect_backoff_sec)
            self.connect()

    def _apply_pacing(self) -> None:
        now = time.time()
        self._recent_order_ts = [ts for ts in self._recent_order_ts if now - ts < 1.0]
        if len(self._recent_order_ts) >= self.config.max_orders_per_second:
            sleep_time = 1.0 - (now - self._recent_order_ts[0])
            if sleep_time > 0:
                time.sleep(sleep_time)
            now = time.time()
            self._recent_order_ts = [ts for ts in self._recent_order_ts if now - ts < 1.0]
        self._recent_order_ts.append(time.time())

    def submit_order(self, order: BrokerOrder) -> str:
        self.ensure_connection()
        self._apply_pacing()
        if order.side.upper() not in {"BUY", "SELL"}:
            raise ValueError("order side must be BUY or SELL")
        if order.qty <= 0:
            raise ValueError("order quantity must be positive")

        signed_qty = order.qty if order.side.upper() == "BUY" else -order.qty
        self._positions[order.symbol] = self._positions.get(order.symbol, 0.0) + signed_qty
        self._order_seq += 1
        oid = f"paper_{order.symbol}_{self._order_seq:08d}"
        self._orders.append({"id": oid, "symbol": order.symbol, "qty": order.qty, "side": order.side.upper()})
        return oid

    def reconcile_positions(self) -> dict[str, float]:
        self.ensure_connection()
        return dict(self._positions)

    def latest_orders(self, limit: int = 20) -> list[dict]:
        return self._orders[-limit:]


def paper_connectivity_test() -> bool:
    adapter = IBKRGatewayAdapter()
    adapter.connect()
    oid = adapter.submit_order(BrokerOrder(symbol="AAPL", qty=1, side="BUY"))
    positions = adapter.reconcile_positions()
    return bool(oid) and positions.get("AAPL", 0.0) == 1.0


def main() -> int:
    parser = argparse.ArgumentParser(description="IBKR Gateway sidecar runtime adapter")
    parser.add_argument("--paper-test", action="store_true")
    args = parser.parse_args()

    if args.paper_test:
        ok = paper_connectivity_test()
        print(f"ibkr_paper_test_ok={ok}")
        return 0 if ok else 1

    adapter = IBKRGatewayAdapter()
    adapter.connect()
    print("ibkr_adapter_ready=true mode=paper")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
