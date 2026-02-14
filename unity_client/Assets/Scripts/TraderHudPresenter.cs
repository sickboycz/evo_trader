using UnityEngine;

namespace EvoCivTrader.UI
{
    public class TraderHudPresenter : MonoBehaviour
    {
        [SerializeField] private string statusText = "DATA: BINANCE (market-data only) | EXECUTION: LOCAL PAPER";

        public string GetStatusText()
        {
            return statusText;
        }
    }
}
