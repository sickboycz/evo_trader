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
