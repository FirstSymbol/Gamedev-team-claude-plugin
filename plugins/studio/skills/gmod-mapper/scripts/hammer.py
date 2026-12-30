"""Hammer++ in the background: python tools/hammer.py <file.vmf> [--check] [--save] [--snap file.png] [--cmd id ...]
--check  "Check for Problems"; --save writes the file ITSELF; --cmd = menu command id. 2D/3D views are not drawn on the hidden desktop."""
import sys, time
from pathlib import Path
import bg
from config import BIN, ROOT

class Hammer:
    def __init__(self, vmf):
        vmf = Path(vmf).resolve(); self.p = bg.Proc([BIN / "hammerplusplus.exe", vmf], BIN); self.log = []
        end = time.time() + 60
        while time.time() < end:
            self.main = next((h for h in self.p.windows() if vmf.name.lower() in bg.text(h).lower()), None)
            if self.main: break
            for h in self.p.windows():  # "did not shut down correctly... load last?" -> No
                if bg.cls(h) == "#32770" and any("shut down" in bg.text(c) for c in bg.children(h)): bg.command(h, 7)
            if self.p.poll() is not None: raise RuntimeError(f"Hammer++ exited, code {self.p.poll()}")
            time.sleep(.3)
        else:
            w = [(bg.text(h), [bg.text(c) for c in bg.children(h) if bg.text(c)][:8]) for h in self.p.windows()]; self.p.kill()
            raise RuntimeError(f"the map did not open, windows: {w}")
        time.sleep(1.5)
    def dialogs(self): return [h for h in self.p.windows() if h != self.main and bg.cls(h) == "#32770"]
    def cmd(self, i, wait=1.0): bg.command(self.main, i); time.sleep(wait)
    def close_dialogs(self):
        for h in self.dialogs(): bg.u.PostMessageW(h, 0x10, 0, 0)
        time.sleep(.3)
    def check(self):
        self.cmd(32930, 1); out = []; end = time.time() + 60
        while not self.dialogs():  # a clean map also shows a window: "No errors were found"
            if time.time() > end: raise RuntimeError("the check window did not appear: result unknown")
            time.sleep(.5)
        time.sleep(1)
        for h in self.dialogs():
            for c in bg.children(h):
                if bg.cls(c) == "ListBox":
                    n = bg.C.c_size_t(); bg.u.SendMessageTimeoutW(c, 0x18B, 0, None, 2, 2000, bg.C.byref(n))
                    for i in range(n.value):
                        b = bg.C.create_unicode_buffer(1024); bg.u.SendMessageTimeoutW(c, 0x189, i, b, 2, 2000, None); out.append(b.value)
                elif bg.text(c): self.log.append(bg.text(c))
        self.close_dialogs(); return out
    def quit(self):
        """Normal close without saving: after a kill the editor thinks it crashed."""
        self.close_dialogs(); bg.u.PostMessageW(self.main, 0x10, 0, 0)
        for _ in range(40):
            time.sleep(.25)
            if self.p.poll() is not None: return
            for h in self.dialogs(): bg.command(h, 7)
        self.p.kill()

if __name__ == "__main__":
    a = sys.argv[1:]; h = Hammer(a[0])
    try:
        print("opened:", bg.text(h.main))
        for i, x in enumerate(a):
            if x == "--cmd": h.cmd(int(a[i+1]), 2)
            if x == "--snap": print(bg.snap(h.main, a[i+1]))
            if x == "--check": r = h.check(); from collections import Counter; print("problems:", len(r), *[f"{n} x {k}" for k, n in Counter(r).most_common(60)], sep="\n  "); print("  window:", h.log[:6])
            if x == "--save": h.cmd(57603, 2); print("saved", [bg.text(d) for d in h.dialogs()])
    finally: h.quit()
