using EvoCiv.Presenters;
using EvoCiv.Status;
using EvoCivTrader.UI.Status;
using UnityEngine;

namespace EvoCivTrader.UI
{
    public sealed class StatusHudBinder : MonoBehaviour, IStatusPanelBinder
    {
        [SerializeField] private HudPresenter hudPresenter;

        public void BindStatus(StatusModel status, ControlPlaneStatus typedStatus)
        {
            if (hudPresenter == null)
            {
                return;
            }
            hudPresenter.Render(typedStatus);
        }
    }
}
