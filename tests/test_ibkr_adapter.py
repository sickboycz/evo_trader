from sidecars.ibkr.adapter import IBKRGatewayAdapter, paper_connectivity_test
from engine_py.execution.broker import BrokerOrder


def test_ibkr_paper_connectivity() -> None:
    assert paper_connectivity_test() is True


def test_ibkr_reconcile_positions() -> None:
    adapter = IBKRGatewayAdapter()
    adapter.connect()
    oid = adapter.submit_order(BrokerOrder(symbol="BTC", qty=1.0, side="BUY"))
    positions = adapter.reconcile_positions()
    assert oid.endswith("00000001")
    assert adapter.latest_orders(1)[0]["id"] == oid
    assert positions["BTC"] == 1.0


def test_ibkr_rejects_bad_order() -> None:
    adapter = IBKRGatewayAdapter()
    adapter.connect()
    try:
        adapter.submit_order(BrokerOrder(symbol="BTC", qty=-1.0, side="BUY"))
    except ValueError as exc:
        assert "quantity" in str(exc)
    else:
        raise AssertionError("Expected invalid quantity rejection")
