using System.Collections.Generic;

namespace EvoCivTrader.Presenters
{
    public static class EventFeedPresenter
    {
        public static List<string> ToDisplayLines(List<Dictionary<string, string>> rows)
        {
            var output = new List<string>();
            foreach (var row in rows)
            {
                string eventType = row.ContainsKey("type") ? row["type"] : "UNKNOWN";
                string step = row.ContainsKey("step") ? row["step"] : "0";
                output.Add("Step " + step + " - " + eventType);
            }
            return output;
        }
    }
}
