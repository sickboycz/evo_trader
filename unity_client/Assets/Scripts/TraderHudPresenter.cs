using UnityEngine;

namespace EvoCivTrader.UI
{
    public class TraderHudPresenter : MonoBehaviour
    {
        [SerializeField] private string statusText = "Awaiting engine snapshot";

        public string GetStatusText()
        {
            return statusText;
        }
    }
}
