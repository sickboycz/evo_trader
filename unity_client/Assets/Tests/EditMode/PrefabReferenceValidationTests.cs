#if UNITY_EDITOR
using EvoCivTrader.UI;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

namespace EvoCiv.Tests.EditMode
{
    public sealed class PrefabReferenceValidationTests
    {
        private static readonly (string Path, string BinderType, string[] RequiredFields)[] PrefabExpectations =
        {
            ("Assets/Prefabs/StatusPanels/StatusHud.prefab", nameof(StatusHudBinder), new[] { "hudPresenter" }),
            ("Assets/Prefabs/StatusPanels/DriftPanel.prefab", nameof(DriftPanelBinder), new[] { "driftSummaryText", "driftSymbolsText", "freezeBannerText" }),
            ("Assets/Prefabs/StatusPanels/FarmsPanel.prefab", nameof(FarmsPanelBinder), new[] { "farmsText" }),
            ("Assets/Prefabs/StatusPanels/SettlementsPanel.prefab", nameof(SettlementsPanelBinder), new[] { "settlementsText" }),
            ("Assets/Prefabs/StatusPanels/PolicyPanel.prefab", nameof(PolicyPanelBinder), new[] { "policyText" }),
            ("Assets/Prefabs/StatusPanels/CalibrationPanel.prefab", nameof(CalibrationPanelBinder), new[] { "calibrationText" }),
        };

        [Test]
        public void Prefabs_HaveMarkerAndWiredSerializedReferences()
        {
            foreach (var entry in PrefabExpectations)
            {
                GameObject prefab = AssetDatabase.LoadAssetAtPath<GameObject>(entry.Path);
                Assert.IsNotNull(prefab, "missing prefab: " + entry.Path);

                StatusPrefabMarker marker = prefab.GetComponent<StatusPrefabMarker>();
                Assert.IsNotNull(marker, "missing marker component: " + entry.Path);
                Assert.AreEqual("v2.4", marker.Version, "invalid marker version: " + entry.Path);

                MonoBehaviour binder = prefab.GetComponent(entry.BinderType) as MonoBehaviour;
                Assert.IsNotNull(binder, "missing binder " + entry.BinderType + " in " + entry.Path);

                SerializedObject serialized = new(binder);
                foreach (string field in entry.RequiredFields)
                {
                    SerializedProperty prop = serialized.FindProperty(field);
                    Assert.IsNotNull(prop, $"{entry.Path}: missing field {field}");
                    Assert.IsNotNull(prop.objectReferenceValue, $"{entry.Path}: field {field} not wired");
                }
            }
        }
    }
}
#endif
