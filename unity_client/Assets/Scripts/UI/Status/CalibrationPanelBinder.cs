using EvoCivTrader.Presenters;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class CalibrationPanelBinder : MonoBehaviour, IStatusPanelBinder
    {
        [SerializeField] private StatusPoller statusPoller;
        [SerializeField] private Text calibrationText;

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

            BindStatus(statusPoller.CurrentStatus, statusPoller.CurrentTypedStatus);
        }

        public void BindStatus(StatusModel status, EvoCiv.Status.ControlPlaneStatus typedStatus)
        {
            if (status == null || calibrationText == null)
            {
                return;
            }

            CalibrationModel calibration = status.calibration ?? new CalibrationModel();
            string[] safeUniverses = calibration.safe_universes ?? new string[0];
            calibrationText.text = HudPresenter.FormatCalibrationPanel(
                "latest",
                safeUniverses,
                calibration.green_threshold,
                calibration.red_threshold
            );
        }
    }
}
