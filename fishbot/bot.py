import logging
import random
import threading
import time

import cv2

from . import system
from .common import LOG_DIR
from .control import PWM, Predictive, TrackFrame
from .detect import Detector
from .recording import RoundLog
from .sell import Seller

log = logging.getLogger("fishbot")

CASTING, WAITING, HOOK, ACQUIRE, FISHING, RESULT, RESET_ROD, SELL = (
    "CASTING", "WAITING", "HOOK", "ACQUIRE", "FISHING", "RESULT", "RESET_ROD", "SELL")


class Interrupted(Exception):
    pass


class Bot(threading.Thread):
    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.t = cfg["timing"]
        self.w = cfg["window"]
        self.debug = cfg["debug"]
        self.det = Detector(cfg)
        self.mouse = system.Mouse()
        c = cfg["control"]
        self.pwm = PWM(self.mouse, c["pwm_period_s"], c["min_duty"], c["max_duty"])
        self.controller = Predictive(c)
        lane = cfg["detect"]["lane"]
        self.track = TrackFrame(lane["min_track_px"] + 20, 1.6 * lane["track_len_px"], lane["track_len_px"])
        self.seller = Seller(self, cfg)
        self.sold_at = 0
        self.running = threading.Event()
        self.quitting = threading.Event()
        self.hwnd = None
        self.grab = None
        self.state = RESET_ROD
        self.started_at = None
        self.first = None
        self.last_progress = -1.0
        self.fails_in_row = 0
        self.resets_in_row = 0
        self.resets_since_round = 0
        self.recasts = 0
        self.collect = False
        self.stats = {"state": "PAUSED", "catches": 0, "misses": 0, "fps": 0.0, "duty": 0.0,
                      "progress": -1.0, "note": "press F8 to start", "timeouts": 0, "no_minigame": 0}

    def toggle(self):
        if self.running.is_set():
            self.pause("paused (F8)")
        else:
            self.resume()

    def resume(self):
        hwnd = system.find_window(self.w["title"], self.w["class"])
        if not hwnd:
            self.stats["note"] = "VRChat window not found"
            return
        if system.is_elevated(system.window_pid(hwnd)) and not system.is_elevated():
            self.stats["note"] = "VRChat is running as admin, so it ignores the bot. Restart VRChat and Steam normally (not as admin)."
            log.info("VRChat is elevated, bot is not")
            return
        self.hwnd = hwnd
        if self.w["lock_size"] and not system.lock_client_size(hwnd, self.w["client_width"], self.w["client_height"]):
            self.stats["note"] = "Couldn't resize VRChat. Make it windowed (Alt+Enter), then press F8."
            log.info("could not lock window size (is VRChat fullscreen?)")
            return
        if self.started_at is None:
            self.started_at = time.time()
        self.state = RESET_ROD
        self.resets_in_row = self.resets_since_round = self.recasts = 0
        self.stats["note"] = "running"
        log.info("RESUME")
        self.running.set()

    def pause(self, why):
        was_running = self.running.is_set()
        self.running.clear()
        self.pwm.enable(False)
        self.mouse.release_all()
        self.stats["state"] = "PAUSED"
        self.stats["note"] = why
        if was_running:
            log.info("PAUSE: %s", why)

    def quit(self):
        self.running.clear()
        self.quitting.set()
        self.pwm.stop()
        self.mouse.release_all()
        log.info("QUIT")

    def _check(self):
        if self.quitting.is_set() or not self.running.is_set():
            raise Interrupted
        if not system.window_alive(self.hwnd):
            self.pause("VRChat window closed")
            raise Interrupted
        if not system.is_foreground(self.hwnd):
            self.pause("VRChat lost focus")
            raise Interrupted

    def _jitter(self, seconds):
        j = self.t["jitter_s"]
        return max(0.0, seconds + random.uniform(-j, j))

    def wait(self, seconds, jitter=True):
        end = time.perf_counter() + (self._jitter(seconds) if jitter else seconds)
        while True:
            self._check()
            left = end - time.perf_counter()
            if left <= 0:
                return
            time.sleep(min(0.03, left))

    def click(self, hold=None, button="left"):
        self._check()
        if self.w["center_cursor"]:
            system.center_cursor(self.hwnd)
        press = self.mouse.left if button == "left" else self.mouse.right
        press(True)
        try:
            time.sleep(self._jitter(self.t["click_hold_s"] if hold is None else hold) or 0.02)
        finally:
            press(False)

    def frame(self):
        return self.grab.grab(self.hwnd)

    def _save(self, folder, keep, tag, img, dated=False):
        folder.mkdir(parents=True, exist_ok=True)
        files = sorted(folder.glob("*.png"), key=lambda p: p.stat().st_mtime)
        for old in files[:max(0, len(files) - keep)]:
            old.unlink()
        img = self.frame() if img is None else img
        stamp = time.strftime("%Y%m%d-%H%M%S" if dated else "%H%M%S") + f"{int(time.time() * 1000) % 1000:03d}"
        cv2.imencode(".png", img)[1].tofile(str(folder / f"{stamp}-{self.state}-{tag}.png"))

    def snapshot(self, tag, img=None):
        if self.debug["snapshots"]:
            self._save(LOG_DIR / "debug", self.debug["keep"], tag, img)

    def event(self, tag, img=None):
        if self.debug["keep_events"]:
            self._save(LOG_DIR / "events", self.debug["keep_events"], tag, img, dated=True)

    def _failed(self):
        self.fails_in_row += 1
        if self.fails_in_row >= 3:
            self.stats["note"] = "Nothing found 3 times in a row. Try another spot or time of day."

    def _limit_reached(self):
        lim = self.cfg["limits"]
        if lim["catch_limit_on"] and lim["max_catches"] and self.stats["catches"] >= lim["max_catches"]:
            return f"Stopped at {lim['max_catches']} caught."
        if (lim["max_session_minutes"] and self.started_at
                and time.time() - self.started_at >= lim["max_session_minutes"] * 60):
            return f"Stopped after {lim['max_session_minutes']} min."
        return None

    def _line(self, settle):
        img = self.frame()
        state = self.det.line_state(img)
        if state == "idle" and settle:
            self.wait(self.t["line_recheck_s"], jitter=False)
            img = self.frame()
            state = self.det.line_state(img)
        return state, img

    def s_reset_rod(self):
        limit = self.cfg["limits"]["max_resets_in_row"]
        if limit and self.resets_since_round >= limit:
            log.info("rod reset %d times in a row, stopping", self.resets_since_round)
            self.pause(f"Rod reset {limit} times in a row, so the bot stopped. Check VRChat, then press F8.")
            raise Interrupted
        self.seller.recover()
        self.resets_in_row += 1
        self.resets_since_round += 1
        for attempt in range(1, max(1, self.t["reset_tries"]) + 1):
            self.click(button="right")
            self.wait(self.t["reset_drop_wait_s"])
            self._check()
            system.send_scancode(self.cfg["keys"]["summon_rod_scancode"])
            self.wait(self.t["reset_summon_wait_s"])
            self.click()
            self.wait(self.t["reset_grab_wait_s"])
            img = self.frame()
            state = self.det.line_state(img)
            if state == "idle":
                break
            log.info("rod not in hand after reset (try %d, line %s)", attempt, state)
            self.event("no-rod", img)
        self.snapshot("after-reset", img)
        self.event(f"reset-{self.resets_in_row}", img)
        if state == "cast":
            self.pause("Rod left lying with its line out. Pick it up, then press F8.")
            raise Interrupted
        return CASTING

    def s_casting(self):
        clicks = 0
        force = self.resets_in_row > 0 or self.collect
        self.collect = False
        while True:
            state, img = self._line(settle=clicks > 0)
            done = state == "cast" or (state is None and clicks)
            if done and (clicks or not force):
                break
            if clicks >= self.t["max_line_clicks"]:
                log.info("line still not out after %d clicks", clicks)
                break
            if clicks:
                log.info("line not out yet, clicking again (%d)", clicks)
                self.snapshot("not-cast", img)
            self.click(hold=self.t["cast_click_s"])
            clicks += 1
            self.wait(self.t["after_click_s"])
        self.snapshot("after-cast", img)
        return WAITING

    def bite_timeout(self):
        rate = self.t["attraction_rate"]
        return next(s for a, s in reversed(self.t["bite_timeouts"]) if rate >= a)

    def s_waiting(self):
        period = 1.0 / self.t["bite_poll_hz"]
        timeout = self.bite_timeout()
        end = time.perf_counter() + timeout
        seen = idle = gone = 0
        next_report = next_watch = time.perf_counter() + self.t["watch_s"]
        while time.perf_counter() < end:
            self._check()
            t0 = time.perf_counter()
            img = self.frame()
            b = self.det.bite(img)
            seen = seen + 1 if b["found"] else 0
            if self.debug["snapshots"] and t0 >= next_report:
                log.info("waiting: biggest white blob %s, bite=%s", b["biggest"], b["found"])
                self.snapshot("waiting", img)
                next_report = t0 + 2.0
            if seen >= self.t["bite_confirm"]:
                log.info("bite (white area %s)", b["area"])
                self.snapshot("bite", img)
                self.resets_in_row = self.recasts = 0
                return HOOK
            if t0 >= next_watch:
                next_watch = t0 + self.t["watch_s"]
                state = self.det.line_state(img)
                idle = idle + 1 if state == "idle" else 0
                gone = gone + 1 if state is None else 0
                if idle >= self.t["idle_confirm"]:
                    self.recasts += 1
                    self.event("idle-wait", img)
                    if self.recasts > self.t["max_recasts"]:
                        log.info("line still not out after %d recasts, resetting", self.recasts - 1)
                        self.recasts = 0
                        return RESET_ROD
                    log.info("line is not out while waiting, casting again")
                    return CASTING
                if gone >= self.t["no_rod_confirm"]:
                    log.info("rod not seen while waiting, resetting")
                    self.event("no-rod-wait", img)
                    return RESET_ROD
            self.wait(max(0.0, period - (time.perf_counter() - t0)), jitter=False)
        self.stats["timeouts"] += 1
        log.info("no bite within %.0fs", timeout)
        self.event("timeout", img)
        self._failed()
        return RESET_ROD

    def s_hook(self):
        self.click()
        return ACQUIRE

    def s_acquire(self):
        confirm = self.cfg["detect"]["confirm_frames"]
        for attempt in range(1, self.t["acquire_retries"] + 1):
            self._check()
            img = self.frame()
            m = self.det.measure(img)
            ok = m.found and m.fish_found
            if not ok and attempt % 4 == 1:
                self.snapshot("acquire", img)
            for _ in range(confirm - 1):
                if not ok:
                    break
                nxt = self.det.measure(self.frame(), m)
                ok = nxt.found
                if ok:
                    m = nxt
            if ok:
                self.fails_in_row = 0
                self.stats["note"] = "running"
                self.first = m
                log.info("minigame found (try %d): track %.0fpx @%.1fdeg, bar %.0f%% of track", attempt,
                         m.track_len, m.lane.angle_deg, (m.bar_hi - m.bar_lo) / max(m.track_len, 1) * 100)
                return FISHING
            self.wait(self.t["acquire_interval_s"], jitter=False)
        self.stats["no_minigame"] += 1
        log.info("minigame not found after %d tries", self.t["acquire_retries"])
        self._failed()
        return RESET_ROD

    def s_fishing(self):
        gone_limit = self.cfg["detect"]["gone_frames"]
        fish_hold = self.cfg["detect"]["fish_hold_s"]
        prev = self.first
        last_fish = None
        self.track.reset()
        self.controller.reset()
        self.pwm.set_duty(self.controller.hover_duty)
        self.pwm.enable(True)
        gone = frames = 0
        last_progress = prev.progress
        t_start = t_fps = next_snap = time.perf_counter()
        rec = RoundLog("round") if self.debug["fishing_csv"] else None
        try:
            while True:
                self._check()
                img = self.frame()
                now = time.perf_counter()
                m = self.det.measure(img, prev)
                if rec:
                    rec.frame(now - t_start, m, self.stats["duty"], self.mouse.left_is_down)
                if self.debug["snapshots"] and now >= next_snap:
                    self.snapshot("fishing", img)
                    next_snap = now + 1.0
                frames += 1
                if now - t_fps >= 1.0:
                    self.stats["fps"] = frames / (now - t_fps)
                    frames, t_fps = 0, now

                gone = 0 if m.found else gone + 1
                if gone == 1:
                    self.snapshot("lost", img)
                if gone >= gone_limit:
                    break
                if not m.found:
                    continue
                prev = m
                if m.fish_found:
                    last_fish = (now, *m.lane.to_screen(m.fish))
                elif last_fish and now - last_fish[0] <= fish_hold:
                    m.fish = (last_fish[1] - m.lane.x0) * m.lane.ux + (last_fish[2] - m.lane.y0) * m.lane.uy
                    m.fish_found = True

                pos = self.track.update(m)
                if pos and m.fish_found:
                    duty = self.controller.update(now, *pos)
                else:
                    duty = self.controller.hover_duty
                self.pwm.set_duty(duty)
                self.stats["duty"] = duty
                if m.progress >= 0:
                    last_progress = self.stats["progress"] = m.progress

                if now - t_start > self.t["max_minigame_s"]:
                    log.info("minigame took too long, resetting")
                    return RESET_ROD
        finally:
            self.pwm.enable(False)
            self.mouse.left(False)
            if rec:
                rec.close()
        self.last_progress = last_progress
        return RESULT

    def s_result(self):
        self.resets_since_round = 0
        p = self.last_progress
        caught = p < 0 or p >= self.cfg["detect"]["meter"]["escape_below"]
        self.stats["catches" if caught else "misses"] += 1
        log.info("RESULT: %s (last progress %.0f%%)  catches=%d misses=%d",
                 "caught" if caught else "escaped", p * 100, self.stats["catches"], self.stats["misses"])
        self.wait(self.t["result_wait_s"])
        if self._limit_reached():
            self.click()
            self.wait(self.t["after_click_s"])
            return CASTING
        s = self.cfg["sell"]
        if s["auto_sell_on"] and self.stats["catches"] - self.sold_at >= s["every"]:
            return SELL
        self.collect = caught
        return CASTING

    def s_sell(self):
        s = self.cfg["sell"]
        self.stats["note"] = "selling"
        log.info("selling after %d caught", self.stats["catches"] - self.sold_at)
        if self.seller.sell():
            self.sold_at = self.stats["catches"]
            self.stats["note"] = f"sold at {self.sold_at} caught"
        else:
            self.sold_at = self.stats["catches"] - s["every"] + s["retry_after"]
            self.stats["note"] = f"sell failed, trying again in {s['retry_after']} catches"
        return RESET_ROD

    def run(self):
        self.grab = system.Grabber()
        self.pwm.start()
        handlers = {RESET_ROD: self.s_reset_rod, CASTING: self.s_casting, WAITING: self.s_waiting,
                    HOOK: self.s_hook, ACQUIRE: self.s_acquire, FISHING: self.s_fishing,
                    RESULT: self.s_result, SELL: self.s_sell}
        try:
            while not self.quitting.is_set():
                if not self.running.is_set():
                    if (self.t["auto_resume_on_focus"] and self.stats["note"] == "VRChat lost focus"
                            and self.hwnd and system.is_foreground(self.hwnd)):
                        self.resume()
                    time.sleep(0.05)
                    continue
                why = self._limit_reached()
                if why:
                    self.pause(why)
                    continue
                try:
                    if self.stats["state"] != self.state:
                        log.info("STATE %s -> %s", self.stats["state"], self.state)
                    self.stats["state"] = self.state
                    self.state = handlers[self.state]()
                except Interrupted:
                    self.pwm.enable(False)
                    self.mouse.release_all()
                    self.seller.turn_back()
                except Exception:
                    log.exception("error in state %s", self.state)
                    self.pause("error - see log")
        finally:
            self.pwm.stop()
            self.mouse.release_all()
            self.grab.close()
