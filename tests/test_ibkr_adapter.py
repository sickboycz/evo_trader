from sidecars.ibkr.adapter import IBKRGatewayAdapter, paper_connectivity_test
from engine_py.execution.broker import BrokerOrder


def test_ibkr_paper_connectivity() -> None:
    assert paper_connectivity_test() is True


def test_ibkr_reconcile_positions() -> None:
    adapter = IBKRGatewayAdapter()
    adapter.connect()
    adapter.submit_order(BrokerOrder(symbol="BTC", qty=1.0, side="BUY"))
    positions = adapter.reconcile_positions()
    assert positions["BTC"] == 1.0
