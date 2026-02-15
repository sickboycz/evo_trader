using EvoCivTrader.Presenters;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class SettlementsPanelBinder : MonoBehaviour, IStatusPanelBinder
    {
        [SerializeField] private Text settlementsText;

        public void BindStatus(StatusModel status, EvoCiv.Status.ControlPlaneStatus typedStatus)
        {
            if (status == null || settlementsText == null)
            {
                return;
            }

            SettlementsModel settlements = status.settlements ?? new SettlementsModel();
            AdminModel admin = status.admin ?? new AdminModel();
            string preset = status.policy_runtime != null ? status.policy_runtime.preset_name : "BALANCED";
            settlementsText.text = HudPresenter.FormatSettlementAdminPanel(
                settlements.villages,
                settlements.towns,
                settlements.cities,
                0.0f,
                admin.admin_load,
                admin.maintenance_multiplier,
                "State",
                preset
            );
        }

        public bool HasRequiredReferences()
        {
            return settlementsText != null;
        }

        public string MissingReferences()
        {
            return settlementsText == null ? "settlementsText" : string.Empty;
        }
    }
}
