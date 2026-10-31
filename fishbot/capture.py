import numpy as np
import mss

from .winutil import client_rect_screen


class Grabber:
    def __init__(self):
        self.sct = mss.mss()

    def grab(self, hwnd):
        x, y, w, h = client_rect_screen(hwnd)
        shot = self.sct.grab({"left": x, "top": y, "width": w, "height": h})
        return np.ascontiguousarray(np.asarray(shot)[:, :, :3])

    def close(self):
        self.sct.close()
