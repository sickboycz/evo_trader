using UnityEngine;

namespace EvoCivTrader.UI
{
    public class TimelineScrubber : MonoBehaviour
    {
        [SerializeField] private int currentStep;

        public void SetStep(int step)
        {
            currentStep = Mathf.Max(0, step);
        }

        public int GetStep()
        {
            return currentStep;
        }
    }
}
