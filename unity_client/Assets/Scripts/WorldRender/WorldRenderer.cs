using UnityEngine;

namespace EvoCivTrader.WorldRender
{
    public class WorldRenderer : MonoBehaviour
    {
        public void RenderFrame(int step)
        {
            Debug.Log("Render frame step=" + step);
        }
    }
}
