using System.Collections;
using System;
using System.Linq;
using EvoCiv.Debugging;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using UnityEngine.UI;

namespace EvoCiv.Tests.PlayMode
{
    public sealed class StatusDashboardPlayModeTests
    {
#if UNITY_EDITOR
        [OneTimeSetUp]
        public void EnsureAssetsBuilt()
        {
            var type = Type.GetType("EvoCiv.Editor.StatusDashboardBuilder, Assembly-CSharp-Editor");
            if (type == null)
            {
                type = AppDomain.CurrentDomain.GetAssemblies()
                    .SelectMany(a => a.GetTypes())
                    .FirstOrDefault(t => t.FullName == "EvoCiv.Editor.StatusDashboardBuilder");
            }
            Assert.IsNotNull(type, "StatusDashboardBuilder type not found");
            var method = type.GetMethod("BuildAll");
            Assert.IsNotNull(method, "BuildAll not found on StatusDashboardBuilder");
            method.Invoke(null, null);
        }
#endif

        [UnityTest]
        public IEnumerator StatusDashboard_HealthyFixture_RendersExpectedSummary()
        {
            yield return SceneManager.LoadSceneAsync("StatusDashboard", LoadSceneMode.Single);
            Assert.AreEqual("StatusDashboard", SceneManager.GetActiveScene().name);

            var controller = UnityEngine.Object.FindObjectOfType<EvoCivTrader.UI.StatusDashboardController>();
            Assert.IsNotNull(controller, "missing StatusDashboardController");
            Assert.IsTrue(controller.ValidateBinderWiring(out string wiring), "wiring failure: " + wiring);
            controller.RenderFixtureByResourcePath("status_samples/status_healthy");
            yield return null;

            var allText = UnityEngine.Object.FindObjectsOfType<Text>(true).Select(t => t.text ?? string.Empty).ToArray();
            Assert.IsTrue(allText.Any(t => t.Contains("HEALTHY")), "missing HEALTHY text");
            Assert.IsFalse(allText.Any(t => t.Contains("EXECUTION FROZEN")), "freeze banner should be empty");
            Assert.IsTrue(allText.Any(t => t.Contains("GREEN")), "missing GREEN drift");
        }

        [UnityTest]
        public IEnumerator StatusDashboard_StaleFixture_ShowsFreezeState()
        {
            yield return SceneManager.LoadSceneAsync("StatusDashboard", LoadSceneMode.Single);
            var controller = UnityEngine.Object.FindObjectOfType<EvoCivTrader.UI.StatusDashboardController>();
            Assert.IsNotNull(controller, "missing StatusDashboardController");
            Assert.IsTrue(controller.ValidateBinderWiring(out string wiring), "wiring failure: " + wiring);
            controller.RenderFixtureByResourcePath("status_samples/status_stale_frozen");
            yield return null;

            var allText = UnityEngine.Object.FindObjectsOfType<Text>(true).Select(t => t.text ?? string.Empty).ToArray();
            Assert.IsTrue(allText.Any(t => t.Contains("FROZEN")), "expected frozen banner text");
            Assert.IsTrue(allText.Any(t => t.Contains("STALE")), "expected stale/feed text");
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
