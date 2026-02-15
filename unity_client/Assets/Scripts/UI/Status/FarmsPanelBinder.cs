using EvoCivTrader.Presenters;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class FarmsPanelBinder : MonoBehaviour, IStatusPanelBinder
    {
        [SerializeField] private Text farmsText;

        public void BindStatus(StatusModel status, EvoCiv.Status.ControlPlaneStatus typedStatus)
        {
            if (status == null || farmsText == null)
            {
                return;
            }

            string text = HudPresenter.FormatTradesToday(status.trades_today) + "\n";
            FarmBudgetRowModel[] rows = status.FarmBudgetRowsOrEmpty();
            if (rows.Length == 0)
            {
                text += "Farm budgets: n/a";
            }
            else
            {
                for (int i = 0; i < rows.Length; i++)
                {
                    FarmBudgetRowModel row = rows[i];
                    text += row.farm_type
                        + " | Budget "
                        + row.budget_remaining
                        + " | Trades "
                        + row.trades_today
                        + " | Turnover "
                        + row.turnover_per_day.ToString("N2")
                        + "\n";
                }
            }
            text += HudPresenter.FormatVentureQuarantineBadge(status.venture_quarantine_active);
            farmsText.text = text;
        }

        public bool HasRequiredReferences()
        {
            return farmsText != null;
        }

        public string MissingReferences()
        {
            return farmsText == null ? "farmsText" : string.Empty;
        }
    }
}
