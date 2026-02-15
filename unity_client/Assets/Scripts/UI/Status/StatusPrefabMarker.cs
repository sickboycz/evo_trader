using UnityEngine;

namespace EvoCivTrader.UI
{
    public sealed class StatusPrefabMarker : MonoBehaviour
    {
        [SerializeField] private string version = "v2.4";

        public string Version => version;
    }
}
