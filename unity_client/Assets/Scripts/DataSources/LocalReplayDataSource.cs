using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using UnityEngine;

namespace EvoCivTrader.DataSources
{
    public class LocalReplayDataSource : IDataSource
    {
        private readonly string artifactPath;

        public LocalReplayDataSource(string artifactPath)
        {
            this.artifactPath = artifactPath;
        }

        public Task<Dictionary<string, object>> LoadRunMetaAsync()
        {
            string path = Path.Combine(artifactPath, "run_meta.json");
            string text = File.Exists(path) ? File.ReadAllText(path) : string.Empty;
            return Task.FromResult(new Dictionary<string, object> { { "raw", text } });
        }

        public Task<List<Dictionary<string, string>>> LoadFramesAsync()
        {
            string path = Path.Combine(artifactPath, "frames.csv");
            string text = File.Exists(path) ? File.ReadAllText(path) : string.Empty;
            return Task.FromResult(new List<Dictionary<string, string>> { new Dictionary<string, string> { { "csv", text } } });
        }

        public Task<List<Dictionary<string, object>>> LoadEventsAsync()
        {
            string path = Path.Combine(artifactPath, "events.ndjson");
            string text = File.Exists(path) ? File.ReadAllText(path) : string.Empty;
            return Task.FromResult(new List<Dictionary<string, object>> { new Dictionary<string, object> { { "raw", text } } });
        }
    }
}
