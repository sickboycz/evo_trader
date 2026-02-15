#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using EvoCiv.Debugging;
using EvoCiv.Networking;
using EvoCiv.Presenters;
using EvoCivTrader.UI;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace EvoCiv.Editor
{
    public static class StatusDashboardBuilder
    {
        private const string ScenePath = "Assets/Scenes/StatusDashboard.unity";
        private const string PrefabRoot = "Assets/Prefabs/StatusPanels";
        private const string ResourceRoot = "Assets/Resources/status_samples";
        private static readonly string[] RequiredFixtures =
        {
            "status_healthy.json",
            "status_degraded.json",
            "status_stale_frozen.json",
            "status_drift_symbol_disabled.json",
            "status_sidecar_restart.json",
        };

        [MenuItem("EvoCiv/Build/Status Dashboard Assets")]
        public static void BuildAll()
        {
            EnsureFolders();
            EnsureFixturesExist();

            GameObject statusHudPrefab = BuildStatusHudPrefab();
            GameObject driftPrefab = BuildPanelPrefab<DriftPanelBinder>("DriftPanel", "driftSummaryText", "driftSymbolsText", "freezeBannerText");
            GameObject farmsPrefab = BuildPanelPrefab<FarmsPanelBinder>("FarmsPanel", "farmsText");
            GameObject settlementsPrefab = BuildPanelPrefab<SettlementsPanelBinder>("SettlementsPanel", "settlementsText");
            GameObject policyPrefab = BuildPanelPrefab<PolicyPanelBinder>("PolicyPanel", "policyText");
            GameObject calibrationPrefab = BuildPanelPrefab<CalibrationPanelBinder>("CalibrationPanel", "calibrationText");

            BuildScene(statusHudPrefab, driftPrefab, farmsPrefab, settlementsPrefab, policyPrefab, calibrationPrefab);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            UnityEngine.Debug.Log("status_dashboard_builder_ok");
        }

        private static void EnsureFolders()
        {
            Directory.CreateDirectory(PrefabRoot);
            Directory.CreateDirectory("Assets/Scenes");
            Directory.CreateDirectory(ResourceRoot);
        }

        private static void EnsureFixturesExist()
        {
            foreach (string fixture in RequiredFixtures)
            {
                string path = Path.Combine(ResourceRoot, fixture);
                if (!File.Exists(path))
                {
                    File.WriteAllText(path, "{}\n");
                }
            }
            AssetDatabase.Refresh();
        }

        private static GameObject BuildStatusHudPrefab()
        {
            GameObject root = new("StatusHud");
            AddMarker(root);

            CreateTextChild(root.transform, "Line1");
            CreateTextChild(root.transform, "Line2");
            CreateTextChild(root.transform, "Banner");

            HudPresenter presenter = root.AddComponent<HudPresenter>();
            SetObjectRef(presenter, "Line1", FindTextChild(root.transform, "Line1"));
            SetObjectRef(presenter, "Line2", FindTextChild(root.transform, "Line2"));
            SetObjectRef(presenter, "Banner", FindTextChild(root.transform, "Banner"));

            StatusHudBinder binder = root.AddComponent<StatusHudBinder>();
            SetObjectRef(binder, "hudPresenter", presenter);

            string path = $"{PrefabRoot}/StatusHud.prefab";
            return SavePrefab(root, path);
        }

        private static GameObject BuildPanelPrefab<TBinder>(string prefabName, params string[] textFieldNames) where TBinder : MonoBehaviour
        {
            GameObject root = new(prefabName);
            AddMarker(root);
            TBinder binder = root.AddComponent<TBinder>();

            foreach (string fieldName in textFieldNames)
            {
                string nodeName = FieldNameToNodeName(fieldName);
                CreateTextChild(root.transform, nodeName);
                SetObjectRef(binder, fieldName, FindTextChild(root.transform, nodeName));
            }

            string path = $"{PrefabRoot}/{prefabName}.prefab";
            return SavePrefab(root, path);
        }

        private static void BuildScene(
            GameObject statusHudPrefab,
            GameObject driftPrefab,
            GameObject farmsPrefab,
            GameObject settlementsPrefab,
            GameObject policyPrefab,
            GameObject calibrationPrefab)
        {
            Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            GameObject canvasGo = new("Canvas");
            Canvas canvas = canvasGo.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvasGo.AddComponent<CanvasScaler>();
            canvasGo.AddComponent<GraphicRaycaster>();

            GameObject controllerGo = new("StatusDashboardController");
            StatusDashboardController controller = controllerGo.AddComponent<StatusDashboardController>();

            GameObject pollerGo = new("StatusPoller");
            StatusPoller poller = pollerGo.AddComponent<StatusPoller>();
            SetObjectRef(controller, "statusPoller", poller);

            CreateTextChild(canvasGo.transform, "UiStaleBannerText");
            SetObjectRef(controller, "uiStaleBannerText", FindTextChild(canvasGo.transform, "UiStaleBannerText"));
            CreateTextChild(canvasGo.transform, "ExecutionStateText");
            SetObjectRef(controller, "executionStateText", FindTextChild(canvasGo.transform, "ExecutionStateText"));

            GameObject auditGo = new("NoRawJsonUiAudit");
            auditGo.AddComponent<NoRawJsonUiAudit>();

            GameObject statusHud = PrefabUtility.InstantiatePrefab(statusHudPrefab) as GameObject;
            GameObject drift = PrefabUtility.InstantiatePrefab(driftPrefab) as GameObject;
            GameObject farms = PrefabUtility.InstantiatePrefab(farmsPrefab) as GameObject;
            GameObject settlements = PrefabUtility.InstantiatePrefab(settlementsPrefab) as GameObject;
            GameObject policy = PrefabUtility.InstantiatePrefab(policyPrefab) as GameObject;
            GameObject calibration = PrefabUtility.InstantiatePrefab(calibrationPrefab) as GameObject;
            if (statusHud == null || drift == null || farms == null || settlements == null || policy == null || calibration == null)
            {
                throw new InvalidOperationException("failed_to_instantiate_prefab");
            }

            statusHud.transform.SetParent(canvasGo.transform, false);
            drift.transform.SetParent(canvasGo.transform, false);
            farms.transform.SetParent(canvasGo.transform, false);
            settlements.transform.SetParent(canvasGo.transform, false);
            policy.transform.SetParent(canvasGo.transform, false);
            calibration.transform.SetParent(canvasGo.transform, false);

            var binders = new List<MonoBehaviour>();
            MonoBehaviour statusHudBinder = statusHud.GetComponent<StatusHudBinder>();
            MonoBehaviour driftBinder = drift.GetComponent<DriftPanelBinder>();
            MonoBehaviour farmsBinder = farms.GetComponent<FarmsPanelBinder>();
            MonoBehaviour settlementsBinder = settlements.GetComponent<SettlementsPanelBinder>();
            MonoBehaviour policyBinder = policy.GetComponent<PolicyPanelBinder>();
            MonoBehaviour calibrationBinder = calibration.GetComponent<CalibrationPanelBinder>();
            if (statusHudBinder == null || driftBinder == null || farmsBinder == null || settlementsBinder == null || policyBinder == null || calibrationBinder == null)
            {
                throw new InvalidOperationException("missing_binder_component");
            }
            binders.Add(statusHudBinder);
            binders.Add(driftBinder);
            binders.Add(farmsBinder);
            binders.Add(settlementsBinder);
            binders.Add(policyBinder);
            binders.Add(calibrationBinder);
            SetObjectArray(controller, "panelBinders", binders);

            SetObjectRef(controller, "fixtureAsset", null);
            SetString(controller, "fixtureResourcePath", "status_samples/status_healthy");
            SetStringArray(
                controller,
                "fixtureCycle",
                new[]
                {
                    "status_samples/status_healthy",
                    "status_samples/status_degraded",
                    "status_samples/status_stale_frozen",
                    "status_samples/status_drift_symbol_disabled",
                    "status_samples/status_sidecar_restart",
                });

            EditorSceneManager.SaveScene(scene, ScenePath);
        }

        private static string FieldNameToNodeName(string fieldName)
        {
            if (string.IsNullOrWhiteSpace(fieldName))
            {
                return "Text";
            }
            return char.ToUpperInvariant(fieldName[0]) + fieldName.Substring(1);
        }

        private static void AddMarker(GameObject root)
        {
            StatusPrefabMarker marker = root.GetComponent<StatusPrefabMarker>();
            if (marker == null)
            {
                marker = root.AddComponent<StatusPrefabMarker>();
            }
            SetString(marker, "version", "v2.4");
        }

        private static GameObject CreateTextChild(Transform parent, string name)
        {
            GameObject child = new(name);
            child.transform.SetParent(parent, false);
            Text text = child.AddComponent<Text>();
            text.text = name + " ready";
            text.font = Resources.GetBuiltinResource<Font>("Arial.ttf");
            return child;
        }

        private static Text FindTextChild(Transform root, string childName)
        {
            Transform found = root.Find(childName);
            if (found == null)
            {
                throw new InvalidOperationException("missing_ui_child:" + childName);
            }
            Text text = found.GetComponent<Text>();
            if (text == null)
            {
                throw new InvalidOperationException("missing_text_component:" + childName);
            }
            return text;
        }

        private static GameObject SavePrefab(GameObject root, string path)
        {
            PrefabUtility.SaveAsPrefabAsset(root, path);
            UnityEngine.Object.DestroyImmediate(root);
            GameObject loaded = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (loaded == null)
            {
                throw new InvalidOperationException("failed_to_load_saved_prefab:" + path);
            }
            return loaded;
        }

        private static void SetObjectRef(UnityEngine.Object target, string fieldName, UnityEngine.Object value)
        {
            SerializedObject serialized = new(target);
            SerializedProperty property = serialized.FindProperty(fieldName);
            if (property == null)
            {
                throw new InvalidOperationException($"missing_field:{target.GetType().Name}.{fieldName}");
            }
            property.objectReferenceValue = value;
            serialized.ApplyModifiedPropertiesWithoutUndo();
        }

        private static void SetObjectArray(UnityEngine.Object target, string fieldName, IReadOnlyList<MonoBehaviour> values)
        {
            SerializedObject serialized = new(target);
            SerializedProperty property = serialized.FindProperty(fieldName);
            if (property == null)
            {
                throw new InvalidOperationException($"missing_field:{target.GetType().Name}.{fieldName}");
            }
            property.arraySize = values.Count;
            for (int idx = 0; idx < values.Count; idx++)
            {
                property.GetArrayElementAtIndex(idx).objectReferenceValue = values[idx];
            }
            serialized.ApplyModifiedPropertiesWithoutUndo();
        }

        private static void SetString(UnityEngine.Object target, string fieldName, string value)
        {
            SerializedObject serialized = new(target);
            SerializedProperty property = serialized.FindProperty(fieldName);
            if (property == null)
            {
                throw new InvalidOperationException($"missing_field:{target.GetType().Name}.{fieldName}");
            }
            property.stringValue = value;
            serialized.ApplyModifiedPropertiesWithoutUndo();
        }

        private static void SetStringArray(UnityEngine.Object target, string fieldName, IReadOnlyList<string> values)
        {
            SerializedObject serialized = new(target);
            SerializedProperty property = serialized.FindProperty(fieldName);
            if (property == null)
            {
                throw new InvalidOperationException($"missing_field:{target.GetType().Name}.{fieldName}");
            }
            property.arraySize = values.Count;
            for (int idx = 0; idx < values.Count; idx++)
            {
                property.GetArrayElementAtIndex(idx).stringValue = values[idx];
            }
            serialized.ApplyModifiedPropertiesWithoutUndo();
        }
    }
}
#endif
