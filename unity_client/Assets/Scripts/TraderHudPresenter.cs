using UnityEngine;

namespace EvoCivTrader.UI
{
    public class TraderHudPresenter : MonoBehaviour
    {
        [SerializeField] private string statusText = "DATA: BINANCE (market_data_only) | EXECUTION: local_paper | FEED: HEALTHY | FARMS_ONLY=1 | POLICY: rho=2 venture=5% | GO_SCORE=50 | LIVE_TRADING_ENABLED=0";

        public string GetStatusText()
        {
            return statusText;
        }
    }
}
