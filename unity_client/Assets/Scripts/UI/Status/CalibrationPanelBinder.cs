using EvoCivTrader.Presenters;
using EvoCivTrader.UI.Status;
using UnityEngine;
using UnityEngine.UI;

namespace EvoCivTrader.UI
{
    public class CalibrationPanelBinder : MonoBehaviour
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

            if (calibrationText == null)
            {
                return;
            }

            StatusModel status = statusPoller.CurrentStatus;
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
