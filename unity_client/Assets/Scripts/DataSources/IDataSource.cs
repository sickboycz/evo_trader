using System.Collections.Generic;
using System.Threading.Tasks;

namespace EvoCivTrader.DataSources
{
    public interface IDataSource
    {
        Task<Dictionary<string, object>> LoadRunMetaAsync();
        Task<List<Dictionary<string, string>>> LoadFramesAsync();
        Task<List<Dictionary<string, object>>> LoadEventsAsync();
    }
}
