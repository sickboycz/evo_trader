using EvoCivTrader.Presenters;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class PolicyPanelBinder : MonoBehaviour, IStatusPanelBinder
    {
        [SerializeField] private Text policyText;

        public void BindStatus(StatusModel status, EvoCiv.Status.ControlPlaneStatus typedStatus)
        {
            if (status == null || policyText == null)
            {
                return;
            }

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

        public bool HasRequiredReferences()
        {
            return policyText != null;
        }

        public string MissingReferences()
        {
            return policyText == null ? "policyText" : string.Empty;
        }
    }
}
