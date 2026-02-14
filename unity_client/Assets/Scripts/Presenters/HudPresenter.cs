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
    }
}
