"""Hidden Windows desktop: programs run on it without taking the human's focus or mouse."""
import ctypes as C, ctypes.wintypes as W, os, subprocess, time
u, k, g = C.WinDLL("user32", use_last_error=True), C.WinDLL("kernel32", use_last_error=True), C.WinDLL("gdi32")
NAME = "mapkit_bg"
class SI(C.Structure):
    _fields_ = [("cb", W.DWORD), ("r", W.LPWSTR), ("desk", W.LPWSTR), ("title", W.LPWSTR)] + [(f"d{i}", W.DWORD) for i in range(8)] + \
               [("show", W.WORD), ("cb2", W.WORD), ("r2", C.c_void_p), ("i", W.HANDLE), ("o", W.HANDLE), ("e", W.HANDLE)]
class PI(C.Structure): _fields_ = [("hp", W.HANDLE), ("ht", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]
PROC = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u.CreateDesktopW.restype = W.HANDLE; u.CreateDesktopW.argtypes = [W.LPCWSTR, C.c_void_p, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p]
u.SetThreadDesktop.argtypes = [W.HANDLE]; u.EnumDesktopWindows.argtypes = [W.HANDLE, PROC, W.LPARAM]
u.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, W.WPARAM, C.c_void_p, W.UINT, W.UINT, C.c_void_p]
u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]; u.EnumChildWindows.argtypes = [W.HWND, PROC, W.LPARAM]
u.GetWindowDC.restype = g.CreateCompatibleDC.restype = g.CreateCompatibleBitmap.restype = g.SelectObject.restype = C.c_void_p
u.GetWindowDC.argtypes = [W.HWND]; u.ReleaseDC.argtypes = [W.HWND, C.c_void_p]; u.PrintWindow.argtypes = [W.HWND, C.c_void_p, W.UINT]
g.CreateCompatibleDC.argtypes = g.DeleteDC.argtypes = g.DeleteObject.argtypes = [C.c_void_p]
g.CreateCompatibleBitmap.argtypes = [C.c_void_p, C.c_int, C.c_int]; g.SelectObject.argtypes = [C.c_void_p, C.c_void_p]
g.GetDIBits.argtypes = [C.c_void_p, C.c_void_p, W.UINT, W.UINT, C.c_void_p, C.c_void_p, W.UINT]
k.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD, C.c_void_p, W.LPCWSTR, C.c_void_p, C.c_void_p]
k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]; k.GetExitCodeProcess.argtypes = [W.HANDLE, C.c_void_p]
u.SetProcessDPIAware()
_desk = None

def desktop():
    global _desk
    if not _desk:
        _desk = u.CreateDesktopW(NAME, None, None, 0, 0x10000000, None)
        if not _desk or not u.SetThreadDesktop(_desk): raise C.WinError(C.get_last_error())
    return _desk

class Proc:
    def __init__(self, args, cwd, env=None):
        desktop(); s, p = SI(), PI(); s.cb = C.sizeof(s); s.desk = "WinSta0\\" + NAME
        cmd = C.create_unicode_buffer(subprocess.list2cmdline(map(str, args)))
        e = C.create_unicode_buffer("\0".join(f"{a}={b}" for a, b in sorted({**os.environ, **(env or {})}.items())) + "\0\0")
        if not k.CreateProcessW(None, cmd, None, None, False, 0x400, e, str(cwd), C.byref(s), C.byref(p)): raise C.WinError(C.get_last_error())
        self.h, self.pid = p.hp, p.pid
    def poll(self):
        if k.WaitForSingleObject(self.h, 0): return None
        c = W.DWORD(); k.GetExitCodeProcess(self.h, C.byref(c)); return c.value
    def kill(self): subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.pid)], capture_output=True)
    def windows(self):
        out = []
        def cb(h, _):
            p = W.DWORD(); u.GetWindowThreadProcessId(W.HWND(h), C.byref(p))
            if p.value == self.pid and u.IsWindowVisible(W.HWND(h)): out.append(h)
            return True
        u.EnumDesktopWindows(desktop(), PROC(cb), 0); return out

def text(h):
    b = C.create_unicode_buffer(4096); u.SendMessageTimeoutW(h, 0x0D, 4096, b, 2, 2000, None); return b.value
def cls(h):
    b = C.create_unicode_buffer(200); u.GetClassNameW(W.HWND(h), b, 200); return b.value
def children(h):
    out = []; u.EnumChildWindows(h, PROC(lambda c, _: out.append(c) or True), 0); return out
def command(h, i): u.PostMessageW(h, 0x111, i, 0)
def size(h): r = W.RECT(); u.GetWindowRect(W.HWND(h), C.byref(r)); return r.right-r.left, r.bottom-r.top
def snap(h, path):
    from PIL import Image
    w, t = size(h); dc = u.GetWindowDC(h); m = g.CreateCompatibleDC(dc); b = g.CreateCompatibleBitmap(dc, w, t); old = g.SelectObject(m, b)
    u.PrintWindow(h, m, 2); g.SelectObject(m, old)
    hd = (C.c_byte*40)(); C.memmove(hd, (40).to_bytes(4, "little") + w.to_bytes(4, "little") + (-t).to_bytes(4, "little", signed=True) + b"\1\0\x20\0", 16)
    buf = C.create_string_buffer(w*t*4); g.GetDIBits(m, b, 0, t, buf, hd, 0)
    g.DeleteObject(b); g.DeleteDC(m); u.ReleaseDC(h, dc)
    Image.frombuffer("RGB", (w, t), buf, "raw", "BGRX", 0, 1).save(path); return path
