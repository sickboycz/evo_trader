using System.Collections.Generic;

namespace EvoCivTrader.Charts
{
    public static class NavChartPresenter
    {
        public static List<float> BuildSeries(List<float> values)
        {
            return values ?? new List<float>();
        }
    }
}
