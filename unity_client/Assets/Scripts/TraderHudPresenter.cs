using UnityEngine;

namespace EvoCivTrader.UI
{
    public class TraderHudPresenter : MonoBehaviour
    {
        [SerializeField] private string statusText = "DATA: BINANCE (market_data_only) | EXECUTION: local_paper | FEED: HEALTHY | SYMBOLS: BTC,ETH | DRIFT: GREEN | SETTLEMENTS: V/T/C | FARMS_ONLY=1 | GO_SCORE=50 | LIVE_TRADING_ENABLED=0";

        public string GetStatusText()
        {
            return statusText;
        }
    }
}
