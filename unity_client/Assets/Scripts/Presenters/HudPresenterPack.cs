using System;
using UnityEngine;
using UnityEngine.UI;
using EvoCiv.Status;

namespace EvoCiv.Presenters
{
    public sealed class HudPresenter : MonoBehaviour
    {
        public Text? Line1;
        public Text? Line2;
        public Text? Banner;

        public void Render(ControlPlaneStatus s)
        {
            var feed = s.FeedQualityState ?? "N/A";
            var frozen = s.ExecutionFrozen ? "FROZEN (" + (s.FrozenReason ?? "UNKNOWN") + ")" : "RUNNING";
            var stale = s.StalenessSeconds.HasValue ? s.StalenessSeconds.Value.ToString("0.0") + "s" : "N/A";
            var lastBar = s.LastMarketBarCloseTs ?? "N/A";

            var nav = s.Scores?.NavTotal is double navVal ? navVal.ToString("0.00") : "N/A";
            var food = s.Scores?.FoodTotal is double foodVal ? foodVal.ToString("0.00") : "N/A";
            var go = s.Scores?.GoScoreCurrent is double goVal ? goVal.ToString("0.0") : "N/A";

            var sym = s.PolicyRuntime?.TradingSymbol ?? (s.ActiveSymbols != null && s.ActiveSymbols.Count > 0 ? string.Join(",", s.ActiveSymbols) : "N/A");

            if (Line1 != null)
                Line1.text = "DATA " + feed + " | EXEC " + frozen + " | STALE " + stale + " | LAST " + lastBar;

            if (Line2 != null)
                Line2.text = "SYM " + sym + " | NAV " + nav + " | FOOD " + food + " | GO " + go;

            if (Banner != null)
            {
                if (s.ExecutionFrozen)
                    Banner.text = "EXECUTION FROZEN: " + (s.FrozenReason ?? "UNKNOWN");
                else if (string.Equals(feed, "DEGRADED", StringComparison.OrdinalIgnoreCase))
                    Banner.text = "DATA DEGRADED: RISK CLAMP ACTIVE";
                else
                    Banner.text = "";
            }
        }
    }
}
