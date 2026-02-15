using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCiv.Debugging
{
    public sealed class NoRawJsonUiAudit : MonoBehaviour
    {
        public bool Continuous = false;
        [Range(0.5f, 30f)]
        public float IntervalSeconds = 2f;
        public bool ThrowOnFail = false;

        private static readonly Regex JsonLike = new Regex(@"\{.*\}|\"[^\"]+\"\s*:\s*|\[\s*\{", RegexOptions.Compiled);

        private void Start()
        {
            AuditOnce();
            if (Continuous)
                InvokeRepeating(nameof(AuditOnce), IntervalSeconds, IntervalSeconds);
        }

        public void AuditOnce()
        {
            var offenders = new List<string>();
            foreach (var t in FindObjectsOfType<Text>(true))
            {
                if (t == null) continue;
                if (!t.gameObject.activeInHierarchy) continue;

                var s = t.text ?? "";
                if (s.Length < 3) continue;

                if (JsonLike.IsMatch(s))
                    offenders.Add($"{t.gameObject.name}: {Trim(s)}");
            }

            if (offenders.Count == 0) return;

            var msg = "[NoRawJsonUiAudit] JSON-like UI strings detected:\n" + string.Join("\n", offenders);
            Debug.LogError(msg);
            if (ThrowOnFail) throw new Exception(msg);
        }

        private static string Trim(string s)
        {
            s = s.Replace("\n", " ").Replace("\r", " ");
            return s.Length > 140 ? s.Substring(0, 140) + "..." : s;
        }
    }
}
