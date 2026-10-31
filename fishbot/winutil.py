import ctypes
import ctypes.wintypes as wt
import logging
import threading
import time

import win32con
import win32gui
import win32process

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32.OpenProcess.restype = wt.HANDLE


def set_dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def find_window(title="VRChat", cls="UnityWndClass"):
    found = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) == title:
            if not cls or win32gui.GetClassName(hwnd) == cls:
                found.append(hwnd)
        return True

    win32gui.EnumWindows(cb, None)
    return found[0] if found else None


def is_foreground(hwnd):
    return bool(hwnd) and win32gui.GetForegroundWindow() == hwnd


def window_alive(hwnd):
    return bool(hwnd) and win32gui.IsWindow(hwnd)


def client_rect_screen(hwnd):
    l, t, r, b = win32gui.GetClientRect(hwnd)
    x, y = win32gui.ClientToScreen(hwnd, (0, 0))
    return x, y, r - l, b - t


def lock_client_size(hwnd, width, height):
    x, y, w, h = client_rect_screen(hwnd)
    if (w, h) == (width, height):
        return True
    placement = win32gui.GetWindowPlacement(hwnd)
    if placement[1] in (win32con.SW_SHOWMAXIMIZED, win32con.SW_SHOWMINIMIZED):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
    exstyle = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    rect = wt.RECT(0, 0, width, height)
    user32.AdjustWindowRectEx(ctypes.byref(rect), style, False, exstyle)
    wl, wtop, _, _ = win32gui.GetWindowRect(hwnd)
    win32gui.SetWindowPos(hwnd, None, wl, wtop, rect.right - rect.left, rect.bottom - rect.top,
                          win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    time.sleep(0.3)
    return client_rect_screen(hwnd)[2:] == (width, height)


def visible_rect(hwnd):
    rect = wt.RECT()
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
        return rect.left, rect.top, rect.right, rect.bottom
    return win32gui.GetWindowRect(hwnd)


def move_window(hwnd, left, top):
    if win32gui.IsIconic(hwnd):
        return
    vis_l, vis_t, _, _ = visible_rect(hwnd)
    win_l, win_t, _, _ = win32gui.GetWindowRect(hwnd)
    win32gui.SetWindowPos(hwnd, None, left - (vis_l - win_l), top - (vis_t - win_t), 0, 0,
                          win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)


def window_pid(hwnd):
    return win32process.GetWindowThreadProcessId(hwnd)[1]


def is_elevated(pid=None):
    if pid is None:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    proc = kernel32.OpenProcess(0x1000, False, pid)
    if not proc:
        return False
    token = wt.HANDLE()
    try:
        if not advapi32.OpenProcessToken(proc, 0x0008, ctypes.byref(token)):
            return True
        elevated, size = wt.DWORD(), wt.DWORD()
        ok = advapi32.GetTokenInformation(token, 20, ctypes.byref(elevated), 4, ctypes.byref(size))
        kernel32.CloseHandle(token)
        return bool(ok and elevated.value)
    finally:
        kernel32.CloseHandle(proc)


def center_cursor(hwnd):
    x, y, w, h = client_rect_screen(hwnd)
    user32.SetCursorPos(x + w // 2, y + h // 2)


INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wt.UINT


def _send(inp):
    n = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    if n != 1:
        raise OSError(f"SendInput failed (error {ctypes.get_last_error()})")


def _mouse(flags, dx=0, dy=0):
    inp = INPUT(type=INPUT_MOUSE)
    inp.u.mi = MOUSEINPUT(dx, dy, 0, flags, 0, 0)
    _send(inp)


def move_mouse(dx, dy):
    _mouse(MOUSEEVENTF_MOVE, int(dx), int(dy))


def send_scancode(scan, hold=0.05):
    down = INPUT(type=INPUT_KEYBOARD)
    down.u.ki = KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE, 0, 0)
    up = INPUT(type=INPUT_KEYBOARD)
    up.u.ki = KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, 0)
    _send(down)
    time.sleep(hold)
    _send(up)


class Mouse:
    def __init__(self):
        self._lock = threading.Lock()
        self.left_is_down = False
        self.right_is_down = False

    def left(self, down):
        with self._lock:
            if down != self.left_is_down:
                _mouse(MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP)
                self.left_is_down = down

    def right(self, down):
        with self._lock:
            if down != self.right_is_down:
                _mouse(MOUSEEVENTF_RIGHTDOWN if down else MOUSEEVENTF_RIGHTUP)
                self.right_is_down = down

    def release_all(self):
        with self._lock:
            _mouse(MOUSEEVENTF_LEFTUP)
            _mouse(MOUSEEVENTF_RIGHTUP)
            self.left_is_down = self.right_is_down = False


WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_NOREPEAT = 0x4000


def vk_from_name(name):
    name = name.strip().upper()
    if name.startswith("F") and name[1:].isdigit() and 1 <= int(name[1:]) <= 24:
        return 0x6F + int(name[1:])
    raise ValueError(f"Unsupported hotkey {name!r} (use F1..F24)")


class Hotkeys(threading.Thread):
    def __init__(self, mapping):
        super().__init__(daemon=True)
        self.mapping = mapping
        self.ready = threading.Event()
        self.errors = []
        self._tid = None

    def run(self):
        self._tid = kernel32.GetCurrentThreadId()
        callbacks = {}
        for i, (name, cb) in enumerate(self.mapping.items(), start=1):
            if user32.RegisterHotKey(None, i, MOD_NOREPEAT, vk_from_name(name)):
                callbacks[i] = cb
            else:
                self.errors.append(f"{name} (already used by another program?)")
        msg = wt.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self.ready.set()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam in callbacks:
                    try:
                        callbacks[msg.wParam]()
                    except Exception:
                        logging.exception("hotkey callback failed")
        finally:
            for i in callbacks:
                user32.UnregisterHotKey(None, i)

    def start(self):
        super().start()
        self.ready.wait(2)
        return self

    def stop(self):
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
