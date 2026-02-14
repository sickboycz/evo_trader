using UnityEngine;

namespace EvoCivTrader.UI
{
    public class SchemaWarningBanner : MonoBehaviour
    {
        [SerializeField] private bool schemaMismatch;

        public string GetMessage()
        {
            if (schemaMismatch)
            {
                return "Schema mismatch detected. Please refresh replay artifacts.";
            }
            return "Schema OK";
        }
    }
}
