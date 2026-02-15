using System;
using System.Collections;
using EvoCiv.Status;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class StatusPoller : MonoBehaviour
    {
        [SerializeField] private string statusUrl = "http://127.0.0.1:8090/status";
        [SerializeField] private float pollIntervalSeconds = 0.5f;
        [SerializeField] private float maxBackoffSeconds = 5.0f;
        [SerializeField] private float staleAfterSeconds = 5.0f;
        [SerializeField] private Text staleIndicatorText;

        private float nextPollDelay;
        private float lastUpdateRealtime;

        public StatusModel CurrentStatus { get; private set; }
        public ControlPlaneStatus CurrentTypedStatus { get; private set; }
        public long UpdateSequence { get; private set; }
        public event Action<ControlPlaneStatus> StatusUpdated;

        public bool HasStatus => CurrentStatus != null;

        public bool IsUiDataStale
        {
            get
            {
                if (!HasStatus)
                {
                    return true;
                }
                return (Time.realtimeSinceStartup - lastUpdateRealtime) > staleAfterSeconds;
            }
        }

        private void Awake()
        {
            nextPollDelay = Mathf.Max(0.1f, pollIntervalSeconds);
            StartCoroutine(PollLoop());
        }

        private void Update()
        {
            if (staleIndicatorText == null)
            {
                return;
            }
            staleIndicatorText.text = IsUiDataStale ? "STALE UI DATA" : string.Empty;
        }

        private IEnumerator PollLoop()
        {
            while (true)
            {
                yield return StartCoroutine(PollOnce());
                yield return new WaitForSecondsRealtime(nextPollDelay);
            }
        }

        private IEnumerator PollOnce()
        {
            using (UnityWebRequest request = UnityWebRequest.Get(statusUrl))
            {
                yield return request.SendWebRequest();
                if (request.result != UnityWebRequest.Result.Success)
                {
                    nextPollDelay = Mathf.Min(maxBackoffSeconds, nextPollDelay * 2.0f);
                    yield break;
                }

                string jsonText = request.downloadHandler.text;
                StatusModel parsed = null;
                try
                {
                    // Typed parse path:
                    // var status = StatusJson.Parse(jsonText);
                    // hudPresenter.Render(status);
                    ControlPlaneStatus status = StatusJson.Parse(jsonText);
                    CurrentTypedStatus = status;
                    parsed = ControlPlaneStatusMapper.ToUiStatus(status);
                    StatusUpdated?.Invoke(status);
                }
                catch (Exception)
                {
                    if (StatusModel.TryParse(jsonText, out StatusModel legacyParsed))
                    {
                        parsed = legacyParsed;
                    }
                }

                if (parsed == null)
                {
                    nextPollDelay = Mathf.Min(maxBackoffSeconds, nextPollDelay * 2.0f);
                    yield break;
                }

                CurrentStatus = parsed;
                UpdateSequence += 1;
                lastUpdateRealtime = Time.realtimeSinceStartup;
                nextPollDelay = Mathf.Max(0.1f, pollIntervalSeconds);
            }
        }
    }
}
