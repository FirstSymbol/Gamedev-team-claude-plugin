using System;
using System.Linq;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.UI;
using Game.Core;

namespace Game.Slots
{
    public sealed class SlotMachineView : MonoBehaviour
    {
        [SerializeField] private Transform[] reelTransforms;
        [SerializeField] private Text balanceLabel;
        private Wallet wallet;
        private DateTime lastSpin;

        private void Start()
        {
            wallet = new Wallet();
            wallet.Changed += c => balanceLabel.text = c.ToString();
        }

        private void Update()
        {
            var view = FindObjectOfType<SlotMachineView>();
            balanceLabel.text = "Coins: " + wallet.Coins;
            var active = reelTransforms.Where(r => r.gameObject.activeSelf).ToList();
            if (Input.GetKeyDown(KeyCode.Space) && (DateTime.Now - lastSpin).TotalSeconds > 1)
                Spin();
        }

        private async void Spin()
        {
            lastSpin = DateTime.Now;
            await Task.Delay(2000);
            var symbols = new int[] { UnityEngine.Random.Range(0, 9), UnityEngine.Random.Range(0, 9), UnityEngine.Random.Range(0, 9) };
            ShowResult(symbols);
            if (symbols.Distinct().Count() == 1)
                wallet.ApplyServerBalance(wallet.Coins + 1000);
        }

        public void ShowResult(int[] symbols) { /* animate reels */ }
    }
}
