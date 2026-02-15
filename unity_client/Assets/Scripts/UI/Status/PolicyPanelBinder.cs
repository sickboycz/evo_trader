using EvoCivTrader.Presenters;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class PolicyPanelBinder : MonoBehaviour
    {
        [SerializeField] private StatusPoller statusPoller;
        [SerializeField] private Text policyText;

        private long lastSeq = -1;

        private void Update()
        {
            if (statusPoller == null || !statusPoller.HasStatus)
            {
                return;
            }
            if (statusPoller.UpdateSequence == lastSeq)
            {
                return;
            }
            lastSeq = statusPoller.UpdateSequence;

            if (policyText == null)
            {
                return;
            }

            StatusModel status = statusPoller.CurrentStatus;
            PolicyRuntimeModel policy = status.policy_runtime ?? new PolicyRuntimeModel();
            string[] reasons = policy.reasons ?? new string[0];

            policyText.text = HudPresenter.FormatPolicyTaxRate(policy.tax_rate)
                + "\n"
                + HudPresenter.FormatPolicyBudgets(
                    policy.budget_research,
                    policy.budget_scouting,
                    policy.budget_enforcement,
                    policy.budget_automation)
                + "\n"
                + HudPresenter.FormatPolicyRiskPosture(policy.risk_aversion)
                + "\n"
                + HudPresenter.FormatPolicyVentureCap(policy.venture_cap)
                + "\n"
                + HudPresenter.FormatPolicyReasonBullets(reasons);
        }
    }
}
