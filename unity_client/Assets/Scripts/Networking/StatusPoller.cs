using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Networking;
using EvoCiv.Status;

namespace EvoCiv.Networking
{
    public sealed class StatusPoller : MonoBehaviour
    {
        [Header("Endpoint")]
        public string StatusUrl = "http://127.0.0.1:8000/status";

        [Header("Polling")]
        [Range(0.2f, 10f)]
        public float PollHz = 2f;

        [Range(1f, 60f)]
        public float UiStaleSeconds = 5f;

        [Header("Network")]
        [Range(1f, 30f)]
        public float TimeoutSeconds = 5f;

        [Range(1f, 4f)]
        public float ErrorBackoffFactor = 1.5f;

        [Header("Debug")]
        public bool LogErrorsToConsole = true;

        public event Action<ControlPlaneStatus>? OnStatusUpdated;
        public event Action<StatusPollerState>? OnPollerStateChanged;

        private float _baseInterval;
        private float _nextInterval;
        private double _lastOkWall;
        private int _consecutiveErrors;
        private StatusPollerState _state = new();

        private void Awake()
        {
            _baseInterval = 1f / Mathf.Max(0.2f, PollHz);
            _nextInterval = _baseInterval;
            _lastOkWall = Time.realtimeSinceStartupAsDouble;
            _state.StatusUrl = StatusUrl;
        }

        private void OnEnable() => StartCoroutine(PollLoop());

        private IEnumerator PollLoop()
        {
            while (enabled)
            {
                yield return FetchOnce();
                yield return new WaitForSeconds(_nextInterval);
            }
        }

        private IEnumerator FetchOnce()
        {
            _state.StatusUrl = StatusUrl;

            using var req = UnityWebRequest.Get(StatusUrl);
#if UNITY_2020_2_OR_NEWER
            req.timeout = Mathf.CeilToInt(TimeoutSeconds);
#endif
            yield return req.SendWebRequest();

            bool ok = req.result == UnityWebRequest.Result.Success;
            if (!ok)
            {
                _consecutiveErrors++;
                _state.ConsecutiveErrors = _consecutiveErrors;
                _state.LastError = $"{req.error} (HTTP {(int)req.responseCode})";
                _state.LastOkAgeSeconds = Time.realtimeSinceStartupAsDouble - _lastOkWall;
                _state.UiStale = _state.LastOkAgeSeconds > UiStaleSeconds;

                if (LogErrorsToConsole)
                    Debug.LogWarning($"[StatusPoller] status poll failed: {_state.LastError}");

                _nextInterval = Mathf.Min(10f, _baseInterval * Mathf.Pow(ErrorBackoffFactor, _consecutiveErrors));
                OnPollerStateChanged?.Invoke(_state);
                yield break;
            }

            try
            {
                var json = req.downloadHandler.text;
                var status = StatusJson.Parse(json);

                _consecutiveErrors = 0;
                _nextInterval = _baseInterval;
                _lastOkWall = Time.realtimeSinceStartupAsDouble;

                _state.ConsecutiveErrors = 0;
                _state.LastError = null;
                _state.UiStale = false;
                _state.LastOkAgeSeconds = 0;

                OnStatusUpdated?.Invoke(status);
                OnPollerStateChanged?.Invoke(_state);
            }
            catch (Exception ex)
            {
                _consecutiveErrors++;
                _state.ConsecutiveErrors = _consecutiveErrors;
                _state.LastError = $"parse_error: {ex.GetType().Name}";
                _state.LastOkAgeSeconds = Time.realtimeSinceStartupAsDouble - _lastOkWall;
                _state.UiStale = _state.LastOkAgeSeconds > UiStaleSeconds;

                if (LogErrorsToConsole)
                    Debug.LogWarning($"[StatusPoller] status parse failed: {ex.Message}");

                _nextInterval = Mathf.Min(10f, _baseInterval * Mathf.Pow(ErrorBackoffFactor, _consecutiveErrors));
                OnPollerStateChanged?.Invoke(_state);
            }
        }
    }

    public sealed class StatusPollerState
    {
        public string? StatusUrl;
        public bool UiStale;
        public double LastOkAgeSeconds;
        public int ConsecutiveErrors;
        public string? LastError;
    }
}
