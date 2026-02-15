using System.Collections;
using System.IO;
using EvoCiv.Debugging;
using EvoCiv.Status;
using EvoCivTrader.Presenters;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using UnityEngine.UI;

namespace EvoCiv.Tests.PlayMode
{
    public sealed class StatusDashboardPlayModeTests
    {
        private static string LoadFixture(string name)
        {
            string root = Application.dataPath;
            string path = Path.Combine(root, "Fixtures", "status_samples", name);
            Assert.IsTrue(File.Exists(path), "fixture_missing: " + path);
            return File.ReadAllText(path);
        }

        [UnityTest]
        public IEnumerator StatusDashboard_HealthyFixture_RendersExpectedSummary()
        {
            yield return SceneManager.LoadSceneAsync("StatusDashboard", LoadSceneMode.Single);
            Assert.AreEqual("StatusDashboard", SceneManager.GetActiveScene().name);

            var status = StatusJson.Parse(LoadFixture("status_healthy.json"));
            var model = ControlPlaneStatusMapper.ToUiStatus(status);

            Assert.IsTrue(HudPresenter.FormatFeedQualityPill(model.feed_quality_state).Contains("HEALTHY"));
            Assert.AreEqual(string.Empty, HudPresenter.FormatFreezeBanner(model.execution_frozen, model.frozen_reason, model.last_market_bar_close_ts, model.staleness_s));
            Assert.IsTrue(HudPresenter.FormatDriftTrafficLight(model.drift_state).Contains("GREEN"));
            Assert.GreaterOrEqual(model.FarmBudgetRowsOrEmpty().Length, 1);
            Assert.IsTrue(HudPresenter.FormatTradesToday(model.trades_today).Contains("Trades today"));
        }

        [UnityTest]
        public IEnumerator StatusDashboard_StaleFixture_ShowsFreezeState()
        {
            yield return SceneManager.LoadSceneAsync("StatusDashboard", LoadSceneMode.Single);
            var status = StatusJson.Parse(LoadFixture("status_stale.json"));
            var model = ControlPlaneStatusMapper.ToUiStatus(status);

            string freeze = HudPresenter.FormatFreezeBanner(model.execution_frozen, model.frozen_reason, model.last_market_bar_close_ts, model.staleness_s);
            Assert.IsTrue(freeze.Contains("EXECUTION FROZEN"));
            Assert.IsTrue(HudPresenter.FormatLiveness(model.feed_quality_state, false).ToLowerInvariant().Contains("frozen"));
        }

        [UnityTest]
        public IEnumerator StatusDashboard_NoRawJsonAudit_Passes()
        {
            var canvas = new GameObject("Canvas", typeof(Canvas));
            var textGo = new GameObject("HudText", typeof(Text));
            textGo.transform.SetParent(canvas.transform, false);
            var text = textGo.GetComponent<Text>();
            text.text = "Feed: HEALTHY | Drift: GREEN | Trades today: 3";

            var auditGo = new GameObject("Audit", typeof(NoRawJsonUiAudit));
            var audit = auditGo.GetComponent<NoRawJsonUiAudit>();
            audit.ThrowOnFail = true;
            audit.AuditOnce();

            Object.DestroyImmediate(auditGo);
            Object.DestroyImmediate(textGo);
            Object.DestroyImmediate(canvas);
            yield return null;
        }
    }
}
