using System.Collections.Generic;

namespace EvoCivTrader.Presenters
{
    public static class CodeLookupPresenter
    {
        public static string Resolve(Dictionary<string, string> lookup, string key)
        {
            if (lookup == null)
            {
                return "Unknown";
            }
            if (!lookup.ContainsKey(key))
            {
                return "Unknown";
            }
            return lookup[key];
        }
    }
}
