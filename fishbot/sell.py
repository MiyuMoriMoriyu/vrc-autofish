import logging

import cv2
import numpy as np

from . import system
from .common import ROOT

log = logging.getLogger("fishbot")

TEMPLATE = ROOT / "fishbot" / "assets" / "sell_button.png"


class SellFailed(Exception):
    pass


def match(img, tpl, scales, near=None, radius=100):
    x0 = y0 = 0
    if near is not None:
        h, w = img.shape[:2]
        x0, y0 = int(max(0, near[0] - radius)), int(max(0, near[1] - radius))
        img = img[y0:int(min(h, near[1] + radius)), x0:int(min(w, near[0] + radius))]
    best = (-1.0, 0.0, 0.0, 1.0)
    for s in scales:
        t = cv2.resize(tpl, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        if t.shape[0] >= img.shape[0] or t.shape[1] >= img.shape[1]:
            continue
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED))
        if score > best[0]:
            best = (score, x0 + x + t.shape[1] / 2, y0 + y + t.shape[0] / 2, s)
    return best


def scale_steps(lo, hi):
    return np.arange(lo, hi + 1e-6, 0.05)


class SellButton:
    def __init__(self, c, template):
        self.c = c
        self.template = template
        self.scales = scale_steps(*c["scales"])
        self.track_scales = scale_steps(*c["track_scales"])
        self.reset()

    def reset(self):
        self.tpl, self.near = self.template, None

    def visible(self, img):
        return match(img, self.template, self.scales)[0] >= self.c["min_match"]

    def find(self, img):
        if self.near is None:
            score, x, y, s = match(img, self.template, self.scales)
            if score < self.c["min_match"]:
                return None
        else:
            score, x, y, s = match(img, self.tpl, self.track_scales, self.near)
            if score < self.c["track_match"]:
                return None
        th, tw = int(self.tpl.shape[0] * s), int(self.tpl.shape[1] * s)
        top, left = int(y - th / 2), int(x - tw / 2)
        if top >= 0 and left >= 0 and top + th <= img.shape[0] and left + tw <= img.shape[1]:
            self.tpl = img[top:top + th, left:left + tw].copy()
        return x, y

    def expect(self, x, y):
        self.near = (x, y)


class GreenButton:
    def __init__(self, c):
        self.c = c
        self.reset()

    def reset(self):
        self.near = None

    def find(self, img):
        c = self.c
        h, w = img.shape[:2]
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        green = cv2.inRange(hsv, (c["green_h"][0], c["green_min_s"], c["green_min_v"]), (c["green_h"][1], 255, 255))
        white = cv2.inRange(hsv, (0, 0, c["white_min_v"]), (180, c["white_max_s"], 255))
        n, _, stats, _ = cv2.connectedComponentsWithStats(green)
        best = None
        for i in range(1, n):
            x, y, bw, bh, area = stats[i]
            if area < c["min_area"] or bw < c["min_aspect"] * bh or (x > 0.85 * w and y < 0.25 * h):
                continue
            pad = max(int(bw), 10)
            box = white[max(0, y - 2 * pad):y + bh + pad, max(0, x - pad):x + bw + pad]
            if np.count_nonzero(box) < c["min_white"] * box.size:
                continue
            cx, cy = x + bw / 2, y + bh / 2
            rank = -area if self.near is None else np.hypot(cx - self.near[0], cy - self.near[1])
            if best is None or rank < best[0]:
                best = (rank, cx, cy)
        if best is None or (self.near is not None and best[0] > c["track_px"]):
            return None
        return best[1], best[2]

    def expect(self, x, y):
        self.near = (x, y)


class Seller:
    def __init__(self, bot, cfg):
        self.bot = bot
        self.c = cfg["sell"]
        self.key = cfg["keys"]["backpack_scancode"]
        template = cv2.imdecode(np.fromfile(str(TEMPLATE), np.uint8), cv2.IMREAD_COLOR)
        self.sell_button = SellButton(self.c, template)
        self.green_button = GreenButton(self.c)
        self.turned = [0, 0]
        self.k = [self.c["turn_k"], self.c["turn_k"]]

    def turn(self, dx, dy):
        self.bot._check()
        system.move_mouse(dx, dy)
        self.turned[0] += dx
        self.turned[1] += dy

    def turn_back(self):
        dx, dy = self.turned
        if (dx or dy) and system.is_foreground(self.bot.hwnd):
            system.move_mouse(-dx, -dy)
            self.turned = [0, 0]
            log.info("turned back to the fishing spot")

    def recover(self):
        if self.turned != [0, 0]:
            self.turn_back()
            self.bot.wait(self.c["settle_s"], jitter=False)
            if self.sell_button.visible(self.bot.frame()):
                self.toggle_menu()

    def toggle_menu(self):
        self.bot._check()
        system.send_scancode(self.key)
        self.bot.wait(self.c["menu_wait_s"])

    def aim(self, target, what):
        c = self.c
        k = [c["turn_k"], c["turn_k"]]
        gx, gy = -c["stage_px"], 0
        last = None
        target.reset()
        for _ in range(c["aim_tries"]):
            img = self.bot.frame()
            h, w = img.shape[:2]
            spot = target.find(img)
            if spot is None:
                raise SellFailed(f"{what} not found")
            x, y = spot
            dx, dy = x - w / 2, y - h / 2
            if last:
                for axis, moved, before, now in ((0, last[0], last[2], x), (1, last[1], last[3], y)):
                    if abs(moved) >= c["learn_min_counts"]:
                        rate = (now - before) / -moved
                        if c["turn_k_range"][0] < rate < c["turn_k_range"][1]:
                            k[axis] = rate
            ex, ey = dx - gx, dy - gy
            if abs(ex) <= c["tol_px"] and abs(ey) <= c["tol_px"]:
                self.turn(round(dx / k[0]), round(dy / k[1]))
                self.bot.wait(c["hover_s"], jitter=False)
                self.k = k
                return
            step = c["max_step_px"]
            sx, sy = float(np.clip(ex, -step, step)), float(np.clip(ey, -step, step))
            mx, my = round(sx / k[0]), round(sy / k[1])
            self.turn(mx, my)
            last = (mx, my, x, y)
            target.expect(x - sx, y - sy)
            self.bot.wait(c["settle_s"], jitter=False)
        raise SellFailed(f"could not line up with {what}")

    def home_offset(self, home, img):
        y0, y1, x0, x1 = self.c["home_roi"]
        a = np.float32(cv2.cvtColor(home[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY))
        b = np.float32(cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY))
        (sx, sy), response = cv2.phaseCorrelate(a, b)
        return sx, sy, response

    def rod_in_hand(self, img):
        return self.bot.det.line_state(img) is not None

    def unequip(self):
        for _ in range(self.c["unequip_tries"]):
            if not self.rod_in_hand(self.bot.frame()):
                return
            self.bot.click(button="right")
            self.bot.wait(self.bot.t["reset_drop_wait_s"])
            self.bot._check()
            system.send_scancode(self.bot.cfg["keys"]["summon_rod_scancode"])
            self.bot.wait(self.bot.t["reset_summon_wait_s"])
        if self.rod_in_hand(self.bot.frame()):
            raise SellFailed("could not put the rod away")

    def sell(self):
        try:
            self.unequip()
            home = self.bot.frame()
            try:
                self._sell()
            except SellFailed:
                self.bot.event("sell-failed")
                raise
            finally:
                self.turn_back()
        except SellFailed as e:
            log.info("sell failed: %s", e)
            return False
        self.bot.wait(self.c["settle_s"], jitter=False)
        sx, sy, response = self.home_offset(home, self.bot.frame())
        log.info("back at the fishing spot (off by %.1f, %.1f px)", sx, sy)
        if response >= self.c["home_min_response"] and self.c["home_fix_px"] <= max(abs(sx), abs(sy)) <= self.c["home_max_px"]:
            self.bot._check()
            system.move_mouse(round(sx / self.c["turn_k"]), round(sy / self.c["turn_k"]))
        return True

    def open_sell_window(self):
        self.toggle_menu()
        if not self.sell_button.visible(self.bot.frame()):
            self.green_button.reset()
            if self.green_button.find(self.bot.frame()) is not None:
                log.info("sell window is in front of the backpack, using it")
                self.toggle_menu()
                return
            self.toggle_menu()
            if not self.sell_button.visible(self.bot.frame()):
                raise SellFailed("backpack did not open")
        try:
            self.aim(self.sell_button, "sell button")
            self.bot.click(hold=self.c["click_hold_s"])
            self.bot.wait(self.c["click_wait_s"])
        finally:
            self.toggle_menu()

    def press_green(self):
        for attempt in range(self.c["green_clicks"]):
            self.aim(self.green_button, "green sell button")
            self.bot.click(hold=self.c["click_hold_s"])
            self.bot.wait(self.c["sold_wait_s"])
            self.turn(round(self.c["stage_px"] / self.k[0]), 0)
            self.bot.wait(self.c["settle_s"], jitter=False)
            self.green_button.reset()
            if self.green_button.find(self.bot.frame()) is None:
                return
            log.info("sell window still open after clicking (try %d)", attempt + 1)
        raise SellFailed("sell window did not close")

    def _sell(self):
        self.green_button.reset()
        if self.green_button.find(self.bot.frame()) is None:
            self.open_sell_window()
            self.green_button.reset()
            if self.green_button.find(self.bot.frame()) is None:
                self.turn_back()
                self.bot.wait(self.c["settle_s"], jitter=False)
        else:
            log.info("sell window already open")
        self.press_green()
        log.info("sold (turned %d, %d)", *self.turned)
