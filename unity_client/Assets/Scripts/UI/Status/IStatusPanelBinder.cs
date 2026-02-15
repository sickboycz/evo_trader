using EvoCiv.Status;
using EvoCivTrader.UI.Status;

namespace EvoCivTrader.UI
{
    public interface IStatusPanelBinder
    {
        void BindStatus(StatusModel status, ControlPlaneStatus typedStatus);
        bool HasRequiredReferences();
        string MissingReferences();
    }
}
