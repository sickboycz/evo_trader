using System.Globalization;

namespace EvoCivTrader.Presenters
{
    public static class HudPresenter
    {
        public static string FormatNav(float nav)
        {
            return nav.ToString("C2", CultureInfo.InvariantCulture);
        }

        public static string FormatFood(float food)
        {
            return food.ToString("N2", CultureInfo.InvariantCulture);
        }

        public static string FormatGoLive(string goLiveState)
        {
            return "Go-live: " + goLiveState;
        }

        public static string FormatDataPolicy(string policy)
        {
            return "DATA: BINANCE (" + policy + ")";
        }

        public static string FormatExecutionPolicy(string executionMode)
        {
            return "EXECUTION: " + executionMode;
        }

        public static string FormatLiveness(string wsState, bool paperExecutionEnabled)
        {
            string execState = paperExecutionEnabled ? "running" : "frozen";
            return "Liveness: " + wsState + " | Paper " + execState;
        }

        public static string FormatFeedQualityPill(string feedQualityState)
        {
            string quality = string.IsNullOrWhiteSpace(feedQualityState) ? "UNKNOWN" : feedQualityState.Trim().ToUpperInvariant();
            return "Feed: " + quality;
        }

        public static string FormatDegradedBanner(string feedQualityState, string lastMarketBarCloseTs, float? stalenessS)
        {
            if (!string.Equals(feedQualityState, "DEGRADED", System.StringComparison.OrdinalIgnoreCase))
            {
                return string.Empty;
            }

            string stale = stalenessS.HasValue ? stalenessS.Value.ToString("N1", CultureInfo.InvariantCulture) + "s" : "n/a";
            string lastBar = string.IsNullOrWhiteSpace(lastMarketBarCloseTs) ? "n/a" : lastMarketBarCloseTs;
            return "DATA DEGRADED - RISK CLAMP ACTIVE | Last bar " + lastBar + " | Staleness " + stale;
        }

        public static string FormatFreezeBanner(bool executionFrozen, string frozenReason, string lastMarketBarCloseTs, float? stalenessS)
        {
            if (!executionFrozen)
            {
                return string.Empty;
            }

            string reason = frozenReason == "SIM_STALL" ? "SIM STALL" : "DATA STALE";
            string stale = stalenessS.HasValue ? stalenessS.Value.ToString("N1", CultureInfo.InvariantCulture) + "s" : "n/a";
            string lastBar = string.IsNullOrWhiteSpace(lastMarketBarCloseTs) ? "n/a" : lastMarketBarCloseTs;
            return "EXECUTION FROZEN: " + reason + " | Last bar " + lastBar + " | Staleness " + stale;
        }

        public static string FormatLastBarTimestamp(string lastMarketBarCloseTs)
        {
            string value = string.IsNullOrWhiteSpace(lastMarketBarCloseTs) ? "n/a" : lastMarketBarCloseTs;
            return "Last market bar: " + value;
        }

        public static string FormatRecoveryToast(bool executionFrozen, string frozenReason)
        {
            if (executionFrozen)
            {
                return string.Empty;
            }

            if (frozenReason == "DATA_STALE" || frozenReason == "SIM_STALL")
            {
                return "Recovered: execution resumed";
            }

            return string.Empty;
        }

        public static string FormatSidecarRestarts(int restartCount)
        {
            return "Sidecar restarts: " + restartCount.ToString(CultureInfo.InvariantCulture);
        }

        public static string FormatCostDrag(float feeDrag, float slippageDrag)
        {
            return "Costs: fee " + feeDrag.ToString("P3", CultureInfo.InvariantCulture) + ", slip " + slippageDrag.ToString("P3", CultureInfo.InvariantCulture);
        }

        public static string FormatTurnover(float tradesPerDay)
        {
            return "Turnover: " + tradesPerDay.ToString("N2", CultureInfo.InvariantCulture) + " trades/day";
        }
    }
}
