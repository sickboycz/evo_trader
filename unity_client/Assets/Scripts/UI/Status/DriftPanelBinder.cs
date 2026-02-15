using EvoCivTrader.Presenters;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class DriftPanelBinder : MonoBehaviour, IStatusPanelBinder
    {
        [SerializeField] private StatusPoller statusPoller;
        [SerializeField] private Text driftSummaryText;
        [SerializeField] private Text driftSymbolsText;
        [SerializeField] private Text freezeBannerText;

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

            StatusModel status = statusPoller.CurrentStatus;
            BindStatus(status, statusPoller.CurrentTypedStatus);
        }

        public void BindStatus(StatusModel status, EvoCiv.Status.ControlPlaneStatus typedStatus)
        {
            if (status == null)
            {
                return;
            }
            if (driftSummaryText != null)
            {
                driftSummaryText.text = HudPresenter.FormatDriftPanel(
                    status.drift_state,
                    status.drift_score,
                    status.drift_top_contributors,
                    status.drift_reason
                );
            }

            if (driftSymbolsText != null)
            {
                DriftSymbolStateModel[] states = status.DriftSymbolStatesOrEmpty();
                if (states.Length == 0)
                {
                    driftSymbolsText.text = "Per-symbol drift: n/a";
                }
                else
                {
                    string text = "Per-symbol drift:";
                    for (int i = 0; i < states.Length; i++)
                    {
                        DriftSymbolStateModel row = states[i];
                        text += "\n" + row.symbol + ": " + row.drift_state;
                    }
                    driftSymbolsText.text = text;
                }
            }

            if (freezeBannerText != null)
            {
                freezeBannerText.text = HudPresenter.FormatFreezeBanner(
                    status.execution_frozen,
                    status.frozen_reason,
                    status.last_market_bar_close_ts,
                    status.staleness_s
                );
            }
        }
    }
}
