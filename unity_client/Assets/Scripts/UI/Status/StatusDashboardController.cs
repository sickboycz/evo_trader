using System;
using System.Collections.Generic;
using System.IO;
using EvoCiv.Status;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public sealed class StatusDashboardController : MonoBehaviour
    {
        [Header("Sources")]
        [SerializeField] private EvoCiv.Networking.StatusPoller statusPoller;
        [SerializeField] private bool fixtureMode;
        [SerializeField] private string fixtureResourcePath = "status_samples/status_healthy";
        [SerializeField] private TextAsset fixtureAsset;
        [SerializeField] private string[] fixtureCycle = new[] { "status_samples/status_healthy" };
        [SerializeField] private KeyCode nextFixtureKey = KeyCode.F8;
        [SerializeField] private bool enableFixtureCycleInEditor = true;

        [Header("UI")]
        [SerializeField] private Text uiStaleBannerText;
        [SerializeField] private Text executionStateText;
        [SerializeField] private Selectable[] controlsToDisableWhenFrozen;
        [SerializeField] private MonoBehaviour[] panelBinders;

        private readonly List<IStatusPanelBinder> _binders = new();
        private bool _bound;
        private int _fixtureIndex;

        private void Awake()
        {
            _binders.Clear();
            if (panelBinders == null)
            {
                return;
            }

            for (int idx = 0; idx < panelBinders.Length; idx++)
            {
                MonoBehaviour component = panelBinders[idx];
                if (component is IStatusPanelBinder binder)
                {
                    _binders.Add(binder);
                }
            }
        }

        private void OnEnable()
        {
            if (_bound)
            {
                return;
            }
            _bound = true;

            if (statusPoller != null)
            {
                statusPoller.OnStatusUpdated += OnStatusUpdated;
                statusPoller.OnPollerStateChanged += OnPollerStateChanged;
            }

            if (UseFixtureMode())
            {
                if (statusPoller != null)
                {
                    statusPoller.enabled = false;
                }
                RenderFixturePayload();
            }
        }

        private void OnDisable()
        {
            if (!_bound)
            {
                return;
            }
            _bound = false;

            if (statusPoller != null)
            {
                statusPoller.OnStatusUpdated -= OnStatusUpdated;
                statusPoller.OnPollerStateChanged -= OnPollerStateChanged;
            }
        }

        private bool UseFixtureMode()
        {
            if (fixtureMode)
            {
                return true;
            }
            string raw = Environment.GetEnvironmentVariable("STATUS_FIXTURE_MODE") ?? "0";
            string normalized = raw.Trim().ToLowerInvariant();
            return normalized == "1" || normalized == "true" || normalized == "yes" || normalized == "on";
        }

        private void RenderFixturePayload()
        {
            string json = string.Empty;
            if (fixtureAsset != null)
            {
                json = fixtureAsset.text ?? string.Empty;
            }

            if (string.IsNullOrWhiteSpace(json))
            {
                string envPath = Environment.GetEnvironmentVariable("STATUS_FIXTURE_FILE") ?? string.Empty;
                string selectedPath = string.IsNullOrWhiteSpace(envPath) ? fixtureResourcePath : envPath;
                json = LoadFixtureJson(selectedPath);
            }

            if (string.IsNullOrWhiteSpace(json))
            {
                return;
            }

            if (!StatusJson.TryParse(json, out ControlPlaneStatus typed) || typed == null)
            {
                return;
            }
            Dispatch(typed);
        }

        private static string LoadFixtureJson(string fixturePath)
        {
            string normalized = fixturePath.Replace("\\", "/");
            string withoutExt = normalized.EndsWith(".json", StringComparison.OrdinalIgnoreCase)
                ? normalized.Substring(0, normalized.Length - 5)
                : normalized;
            TextAsset fromResources = Resources.Load<TextAsset>(withoutExt);
            if (fromResources != null && !string.IsNullOrWhiteSpace(fromResources.text))
            {
                return fromResources.text;
            }

#if UNITY_EDITOR
            string absolute = Path.Combine(Directory.GetCurrentDirectory(), normalized);
            if (File.Exists(absolute))
            {
                return File.ReadAllText(absolute);
            }
#endif
            return string.Empty;
        }

        private void OnStatusUpdated(ControlPlaneStatus typed)
        {
            Dispatch(typed);
        }

        private void OnPollerStateChanged(EvoCiv.Networking.StatusPollerState pollerState)
        {
            if (uiStaleBannerText == null)
            {
                return;
            }
            uiStaleBannerText.text = pollerState != null && pollerState.UiStale ? "STALE UI DATA" : string.Empty;
        }

        private void Dispatch(ControlPlaneStatus typed)
        {
            StatusModel mapped = ControlPlaneStatusMapper.ToUiStatus(typed);
            for (int idx = 0; idx < _binders.Count; idx++)
            {
                _binders[idx].BindStatus(mapped, typed);
            }
            if (executionStateText != null)
            {
                executionStateText.text = typed.ExecutionFrozen ? "Execution disabled while frozen" : string.Empty;
            }
            if (controlsToDisableWhenFrozen != null)
            {
                bool enabled = !typed.ExecutionFrozen;
                for (int idx = 0; idx < controlsToDisableWhenFrozen.Length; idx++)
                {
                    Selectable control = controlsToDisableWhenFrozen[idx];
                    if (control != null)
                    {
                        control.interactable = enabled;
                    }
                }
            }
        }

        private void Update()
        {
            if (!UseFixtureMode())
            {
                return;
            }
#if UNITY_EDITOR
            if (!enableFixtureCycleInEditor)
            {
                return;
            }
            if (!Input.GetKeyDown(nextFixtureKey))
            {
                return;
            }
            CycleFixture();
#endif
        }

        public void CycleFixture()
        {
            if (fixtureCycle == null || fixtureCycle.Length == 0)
            {
                return;
            }
            _fixtureIndex = (_fixtureIndex + 1) % fixtureCycle.Length;
            string path = fixtureCycle[_fixtureIndex];
            string json = LoadFixtureJson(path);
            if (!StatusJson.TryParse(json, out ControlPlaneStatus typed) || typed == null)
            {
                return;
            }
            Dispatch(typed);
        }

        public bool ValidateBinderWiring(out string message)
        {
            List<string> failures = new();
            for (int idx = 0; idx < _binders.Count; idx++)
            {
                IStatusPanelBinder binder = _binders[idx];
                if (!binder.HasRequiredReferences())
                {
                    failures.Add(binder.GetType().Name + ": " + binder.MissingReferences());
                }
            }
            message = string.Join("; ", failures);
            return failures.Count == 0;
        }

        public void RenderFixtureByResourcePath(string resourcePath)
        {
            string json = LoadFixtureJson(resourcePath);
            if (!StatusJson.TryParse(json, out ControlPlaneStatus typed) || typed == null)
            {
                return;
            }
            Dispatch(typed);
        }
    }
}
