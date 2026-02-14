using System.Collections.Generic;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Networking;

namespace EvoCivTrader.DataSources
{
    public class ApiDataSource : IDataSource
    {
        private readonly string baseUrl;

        public ApiDataSource(string baseUrl)
        {
            this.baseUrl = baseUrl;
        }

        public async Task<Dictionary<string, object>> LoadRunMetaAsync()
        {
            string json = await GetTextAsync(baseUrl + "/run_meta");
            return new Dictionary<string, object> { { "raw", json } };
        }

        public async Task<List<Dictionary<string, string>>> LoadFramesAsync()
        {
            string csv = await GetTextAsync(baseUrl + "/frames.csv");
            return new List<Dictionary<string, string>> { new Dictionary<string, string> { { "csv", csv } } };
        }

        public async Task<List<Dictionary<string, object>>> LoadEventsAsync()
        {
            string json = await GetTextAsync(baseUrl + "/events");
            return new List<Dictionary<string, object>> { new Dictionary<string, object> { { "raw", json } } };
        }

        private static async Task<string> GetTextAsync(string url)
        {
            using UnityWebRequest request = UnityWebRequest.Get(url);
            var operation = request.SendWebRequest();
            while (!operation.isDone)
            {
                await Task.Yield();
            }
            if (request.result != UnityWebRequest.Result.Success)
            {
                Debug.LogWarning("ApiDataSource request failed: " + request.error);
                return string.Empty;
            }
            return request.downloadHandler.text;
        }
    }
}
