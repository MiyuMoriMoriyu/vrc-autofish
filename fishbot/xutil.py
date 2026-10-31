import ctypes
import ctypes.util
import logging
import os
import select
import threading
import time

import numpy as np

c_long, c_ulong, c_int, c_uint, c_void_p = ctypes.c_long, ctypes.c_ulong, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p

x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
xtst = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")

ANY_TYPE = 0
ZPIXMAP = 2
KEY_PRESS, KEY_RELEASE = 2, 3
IS_VIEWABLE = 2
BAD_ACCESS = 10
X_GRAB_KEY = 33
LOCK_MASK, MOD2_MASK = 1 << 1, 1 << 4
GRAB_ASYNC = 1
SUBSTRUCTURE_MASK = (1 << 19) | (1 << 20)
CLIENT_MESSAGE = 33


class XErrorEvent(ctypes.Structure):
    _fields_ = [("type", c_int), ("display", c_void_p), ("resourceid", c_ulong), ("serial", c_ulong),
                ("error_code", ctypes.c_ubyte), ("request_code", ctypes.c_ubyte), ("minor_code", ctypes.c_ubyte)]


class XWindowAttributes(ctypes.Structure):
    _fields_ = [("x", c_int), ("y", c_int), ("width", c_int), ("height", c_int), ("border_width", c_int),
                ("depth", c_int), ("visual", c_void_p), ("root", c_ulong), ("c_class", c_int),
                ("bit_gravity", c_int), ("win_gravity", c_int), ("backing_store", c_int),
                ("backing_planes", c_ulong), ("backing_pixel", c_ulong), ("save_under", c_int),
                ("colormap", c_ulong), ("map_installed", c_int), ("map_state", c_int),
                ("all_event_masks", c_long), ("your_event_mask", c_long), ("do_not_propagate_mask", c_long),
                ("override_redirect", c_int), ("screen", c_void_p)]


class ImageFuncs(ctypes.Structure):
    _fields_ = [("create_image", c_void_p), ("destroy_image", ctypes.CFUNCTYPE(c_int, c_void_p)),
                ("get_pixel", c_void_p), ("put_pixel", c_void_p), ("sub_image", c_void_p), ("add_pixel", c_void_p)]


class XImage(ctypes.Structure):
    _fields_ = [("width", c_int), ("height", c_int), ("xoffset", c_int), ("format", c_int),
                ("data", ctypes.POINTER(ctypes.c_ubyte)), ("byte_order", c_int), ("bitmap_unit", c_int),
                ("bitmap_bit_order", c_int), ("bitmap_pad", c_int), ("depth", c_int), ("bytes_per_line", c_int),
                ("bits_per_pixel", c_int), ("red_mask", c_ulong), ("green_mask", c_ulong), ("blue_mask", c_ulong),
                ("obdata", c_void_p), ("f", ImageFuncs)]


class XKeyEvent(ctypes.Structure):
    _fields_ = [("type", c_int), ("serial", c_ulong), ("send_event", c_int), ("display", c_void_p),
                ("window", c_ulong), ("root", c_ulong), ("subwindow", c_ulong), ("time", c_ulong),
                ("x", c_int), ("y", c_int), ("x_root", c_int), ("y_root", c_int), ("state", c_uint),
                ("keycode", c_uint), ("same_screen", c_int)]


class XClientMessageEvent(ctypes.Structure):
    _fields_ = [("type", c_int), ("serial", c_ulong), ("send_event", c_int), ("display", c_void_p),
                ("window", c_ulong), ("message_type", c_ulong), ("format", c_int), ("data", c_long * 5)]


class XEvent(ctypes.Union):
    _fields_ = [("type", c_int), ("xkey", XKeyEvent), ("xclient", XClientMessageEvent), ("pad", c_long * 24)]


ERROR_HANDLER = ctypes.CFUNCTYPE(c_int, c_void_p, ctypes.POINTER(XErrorEvent))

x11.XOpenDisplay.restype = c_void_p
x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
x11.XDefaultRootWindow.restype = c_ulong
x11.XDefaultRootWindow.argtypes = [c_void_p]
x11.XInternAtom.restype = c_ulong
x11.XInternAtom.argtypes = [c_void_p, ctypes.c_char_p, c_int]
x11.XGetWindowProperty.argtypes = [c_void_p, c_ulong, c_ulong, c_long, c_long, c_int, c_ulong,
                                   ctypes.POINTER(c_ulong), ctypes.POINTER(c_int), ctypes.POINTER(c_ulong),
                                   ctypes.POINTER(c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte))]
x11.XFree.argtypes = [c_void_p]
x11.XGetWindowAttributes.argtypes = [c_void_p, c_ulong, ctypes.POINTER(XWindowAttributes)]
x11.XTranslateCoordinates.argtypes = [c_void_p, c_ulong, c_ulong, c_int, c_int, ctypes.POINTER(c_int),
                                      ctypes.POINTER(c_int), ctypes.POINTER(c_ulong)]
x11.XGetImage.restype = ctypes.POINTER(XImage)
x11.XGetImage.argtypes = [c_void_p, c_ulong, c_int, c_int, c_uint, c_uint, c_ulong, c_int]
x11.XResizeWindow.argtypes = [c_void_p, c_ulong, c_uint, c_uint]
x11.XSendEvent.argtypes = [c_void_p, c_ulong, c_int, c_long, ctypes.POINTER(XEvent)]
x11.XFlush.argtypes = [c_void_p]
x11.XSync.argtypes = [c_void_p, c_int]
x11.XStringToKeysym.restype = c_ulong
x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
x11.XKeysymToKeycode.restype = ctypes.c_ubyte
x11.XKeysymToKeycode.argtypes = [c_void_p, c_ulong]
x11.XGrabKey.argtypes = [c_void_p, c_int, c_uint, c_ulong, c_int, c_int, c_int]
x11.XUngrabKey.argtypes = [c_void_p, c_int, c_uint, c_ulong]
x11.XConnectionNumber.argtypes = [c_void_p]
x11.XPending.argtypes = [c_void_p]
x11.XNextEvent.argtypes = [c_void_p, ctypes.POINTER(XEvent)]
x11.XCloseDisplay.argtypes = [c_void_p]
x11.XkbSetDetectableAutoRepeat.argtypes = [c_void_p, c_int, ctypes.POINTER(c_int)]
x11.XSetErrorHandler.argtypes = [ERROR_HANDLER]
x11.XSetErrorHandler.restype = c_void_p
xtst.XTestFakeKeyEvent.argtypes = [c_void_p, c_uint, c_int, c_ulong]
xtst.XTestFakeButtonEvent.argtypes = [c_void_p, c_uint, c_int, c_ulong]
xtst.XTestFakeMotionEvent.argtypes = [c_void_p, c_int, c_int, c_int, c_ulong]
xtst.XTestFakeRelativeMotionEvent.argtypes = [c_void_p, c_int, c_int, c_ulong]

_grab_errors = set()


def _on_error(display, event):
    e = event.contents
    if e.error_code == BAD_ACCESS and e.request_code == X_GRAB_KEY:
        _grab_errors.add(display)
    return 0


_handler = ERROR_HANDLER(_on_error)
x11.XInitThreads()
x11.XSetErrorHandler(_handler)
_local = threading.local()
_atoms = {}


def _dpy():
    d = getattr(_local, "dpy", None)
    if d is None:
        d = x11.XOpenDisplay(None)
        if not d:
            raise OSError("Can't open the X display. Start Fish Bot from your desktop session.")
        _local.dpy = d
    return d


def _root(d):
    return x11.XDefaultRootWindow(d)


def _atom(d, name):
    if name not in _atoms:
        _atoms[name] = x11.XInternAtom(d, name.encode(), False)
    return _atoms[name]


def _prop(d, win, name):
    kind, fmt, n, after = c_ulong(), c_int(), c_ulong(), c_ulong()
    data = ctypes.POINTER(ctypes.c_ubyte)()
    status = x11.XGetWindowProperty(d, win, _atom(d, name), 0, 1 << 16, False, ANY_TYPE, ctypes.byref(kind),
                                    ctypes.byref(fmt), ctypes.byref(n), ctypes.byref(after), ctypes.byref(data))
    if status != 0 or not data:
        return None
    try:
        if fmt.value == 32:
            return list(ctypes.cast(data, ctypes.POINTER(c_ulong))[:n.value])
        return ctypes.string_at(data, n.value)
    finally:
        x11.XFree(data)


def _attrs(d, win):
    a = XWindowAttributes()
    return a if win and x11.XGetWindowAttributes(d, win, ctypes.byref(a)) else None


def _title(d, win):
    raw = _prop(d, win, "_NET_WM_NAME") or _prop(d, win, "WM_NAME") or b""
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else ""


def _states(d, win):
    return set(_prop(d, win, "_NET_WM_STATE") or [])


def _client_message(d, win, kind, *data):
    ev = XEvent()
    ev.xclient.type = CLIENT_MESSAGE
    ev.xclient.window = win
    ev.xclient.message_type = _atom(d, kind)
    ev.xclient.format = 32
    for i, v in enumerate(data):
        ev.xclient.data[i] = v
    x11.XSendEvent(d, _root(d), False, SUBSTRUCTURE_MASK, ctypes.byref(ev))
    x11.XFlush(d)


def set_dpi_aware():
    pass


def find_window(title="VRChat", cls=None):
    d = _dpy()
    for win in _prop(d, _root(d), "_NET_CLIENT_LIST") or []:
        a = _attrs(d, win)
        if a and a.map_state == IS_VIEWABLE and _title(d, win) == title:
            return win
    return None


def is_foreground(win):
    d = _dpy()
    return bool(win) and (_prop(d, _root(d), "_NET_ACTIVE_WINDOW") or [0])[0] == win


def window_alive(win):
    return _attrs(_dpy(), win) is not None


def client_rect_screen(win):
    d = _dpy()
    a = _attrs(d, win)
    if a is None:
        raise OSError("VRChat window is gone")
    x, y, child = c_int(), c_int(), c_ulong()
    x11.XTranslateCoordinates(d, win, _root(d), 0, 0, ctypes.byref(x), ctypes.byref(y), ctypes.byref(child))
    return x.value, y.value, a.width, a.height


def lock_client_size(win, width, height):
    if client_rect_screen(win)[2:] == (width, height):
        return True
    d = _dpy()
    for state in ("_NET_WM_STATE_FULLSCREEN", "_NET_WM_STATE_MAXIMIZED_VERT", "_NET_WM_STATE_MAXIMIZED_HORZ"):
        if _atom(d, state) in _states(d, win):
            _client_message(d, win, "_NET_WM_STATE", 0, _atom(d, state), 0, 2)
    x11.XResizeWindow(d, win, width, height)
    x11.XFlush(d)
    end = time.monotonic() + 1.5
    while time.monotonic() < end:
        time.sleep(0.1)
        if client_rect_screen(win)[2:] == (width, height):
            return True
    return False


def visible_rect(win):
    left, right, top, bottom = (_prop(_dpy(), win, "_NET_FRAME_EXTENTS") or [0, 0, 0, 0])[:4]
    x, y, w, h = client_rect_screen(win)
    return x - left, y - top, x + w + right, y + h + bottom


def move_window(win, left, top):
    d = _dpy()
    if _atom(d, "_NET_WM_STATE_HIDDEN") in _states(d, win):
        return
    _client_message(d, win, "_NET_MOVERESIZE_WINDOW", 1 | (1 << 8) | (1 << 9) | (2 << 12), left, top, 0, 0)


def window_pid(win):
    return (_prop(_dpy(), win, "_NET_WM_PID") or [0])[0]


def is_elevated(pid=None):
    return False


def center_cursor(win):
    x, y, w, h = client_rect_screen(win)
    d = _dpy()
    xtst.XTestFakeMotionEvent(d, -1, x + w // 2, y + h // 2, 0)
    x11.XFlush(d)


def move_mouse(dx, dy):
    d = _dpy()
    xtst.XTestFakeRelativeMotionEvent(d, int(dx), int(dy), 0)
    x11.XFlush(d)


def send_scancode(scan, hold=0.05):
    d = _dpy()
    xtst.XTestFakeKeyEvent(d, scan + 8, True, 0)
    x11.XFlush(d)
    time.sleep(hold)
    xtst.XTestFakeKeyEvent(d, scan + 8, False, 0)
    x11.XFlush(d)


def _button(button, down):
    d = _dpy()
    xtst.XTestFakeButtonEvent(d, button, down, 0)
    x11.XFlush(d)


class Mouse:
    def __init__(self):
        self._lock = threading.Lock()
        self.left_is_down = False
        self.right_is_down = False

    def left(self, down):
        with self._lock:
            if down != self.left_is_down:
                _button(1, down)
                self.left_is_down = down

    def right(self, down):
        with self._lock:
            if down != self.right_is_down:
                _button(3, down)
                self.right_is_down = down

    def release_all(self):
        with self._lock:
            _button(1, False)
            _button(3, False)
            self.left_is_down = self.right_is_down = False


class Grabber:
    def grab(self, win):
        d = _dpy()
        a = _attrs(d, win)
        img = x11.XGetImage(d, win, 0, 0, a.width, a.height, 0xFFFFFFFF, ZPIXMAP) if a else None
        if not img:
            raise OSError("Couldn't capture the VRChat window")
        try:
            im = img.contents
            if im.bits_per_pixel != 32:
                raise OSError(f"Unsupported screen format ({im.bits_per_pixel} bits per pixel)")
            raw = np.ctypeslib.as_array(im.data, shape=(im.height, im.bytes_per_line))
            return np.ascontiguousarray(raw[:, :im.width * 4].reshape(im.height, im.width, 4)[:, :, :3])
        finally:
            img.contents.f.destroy_image(ctypes.cast(img, c_void_p))

    def close(self):
        pass


class Hotkeys(threading.Thread):
    def __init__(self, mapping):
        super().__init__(daemon=True)
        self.mapping = mapping
        self.ready = threading.Event()
        self.errors = []
        self._wake_r, self._wake_w = os.pipe()

    def run(self):
        d = x11.XOpenDisplay(None)
        if not d:
            self.errors = [f"{name} (no X display)" for name in self.mapping]
            self.ready.set()
            return
        root = _root(d)
        x11.XkbSetDetectableAutoRepeat(d, True, None)
        callbacks, held = {}, set()
        for name, cb in self.mapping.items():
            code = x11.XKeysymToKeycode(d, x11.XStringToKeysym(name.strip().upper().encode()))
            if not code:
                self.errors.append(f"{name} (unknown key)")
                continue
            _grab_errors.discard(d)
            for mods in (0, LOCK_MASK, MOD2_MASK, LOCK_MASK | MOD2_MASK):
                x11.XGrabKey(d, code, mods, root, False, GRAB_ASYNC, GRAB_ASYNC)
            x11.XSync(d, False)
            if d in _grab_errors:
                self.errors.append(f"{name} (already used by another program?)")
                for mods in (0, LOCK_MASK, MOD2_MASK, LOCK_MASK | MOD2_MASK):
                    x11.XUngrabKey(d, code, mods, root)
            else:
                callbacks[code] = cb
        self.ready.set()
        fd = x11.XConnectionNumber(d)
        ev = XEvent()
        try:
            while True:
                x11.XFlush(d)
                ready, _, _ = select.select([fd, self._wake_r], [], [])
                if self._wake_r in ready:
                    break
                while x11.XPending(d):
                    x11.XNextEvent(d, ctypes.byref(ev))
                    code = ev.xkey.keycode
                    if ev.type == KEY_RELEASE:
                        held.discard(code)
                    elif ev.type == KEY_PRESS and code in callbacks and code not in held:
                        held.add(code)
                        try:
                            callbacks[code]()
                        except Exception:
                            logging.exception("hotkey callback failed")
        finally:
            x11.XCloseDisplay(d)

    def start(self):
        super().start()
        self.ready.wait(2)
        return self

    def stop(self):
        os.write(self._wake_w, b"x")
