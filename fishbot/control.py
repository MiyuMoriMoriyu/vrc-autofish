import bisect
import threading
import time


class TrackFrame:
    def __init__(self, min_len, max_len, fallback_len, keep=25):
        self.min_len, self.max_len, self.fallback_len, self.keep = min_len, max_len, fallback_len, keep
        self.reset()

    def reset(self):
        self.bottoms, self.lengths = [], []
        self.fallback_bottom = None

    def update(self, m):
        if self.min_len <= m.track_len <= self.max_len:
            self.bottoms = (self.bottoms + [m.screen_y(m.track_lo)])[-self.keep:]
            self.lengths = (self.lengths + [m.track_len])[-self.keep:]
        if self.bottoms and self.fallback_bottom is None:
            bottom, length = _median(self.bottoms), _median(self.lengths)
        else:
            if self.fallback_bottom is None:
                self.fallback_bottom = m.screen_y(m.bar_center) + self.fallback_len / 2
            bottom, length = self.fallback_bottom, self.fallback_len

        def pos(s):
            return (bottom - m.screen_y(s)) / length

        half = (m.bar_hi - m.bar_lo) / length / 2
        return pos(m.bar_center), pos(m.fish), half - 0.05, 1 - half + 0.05


def _median(values):
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


class Predictive:
    def __init__(self, c):
        p = c["predictive"]
        self.thrust, self.gravity, self.drag = p["thrust"], p["gravity"], p["drag"]
        self.lag, self.horizon, self.step = p["lag_s"], p["horizon_s"], p["step_s"]
        self.vel_window, self.fish_lead = p["velocity_window_s"], p["fish_lead"]
        self.candidates = [i / 10 for i in range(11)]
        self.reset()

    @property
    def hover_duty(self):
        return 100.0 * self.gravity / self.thrust

    def reset(self):
        self.obs = []
        self.sent_t = []
        self.sent_u = []

    def _sent_at(self, t):
        i = bisect.bisect_right(self.sent_t, t) - 1
        return self.sent_u[i] if i >= 0 else 0.0

    def _estimate(self, t):
        recent = [o for o in self.obs if o[0] >= t - self.vel_window]
        if len(recent) < 3:
            return 0.0, 0.0
        n = len(recent)
        tm = sum(o[0] for o in recent) / n
        bm = sum(o[1] for o in recent) / n
        fm = sum(o[2] for o in recent) / n
        den = sum((o[0] - tm) ** 2 for o in recent) or 1e-6
        bar_v = sum((o[0] - tm) * (o[1] - bm) for o in recent) / den
        fish_v = sum((o[0] - tm) * (o[2] - fm) for o in recent) / den
        return bar_v, fish_v

    def _advance(self, p, v, u, lo, hi):
        dt = self.step
        v += (self.thrust * u - self.gravity - self.drag * v) * dt
        p += v * dt
        if p < lo:
            return lo, max(v, 0.0), True
        if p > hi:
            return hi, min(v, 0.0), True
        return p, v, False

    def update(self, t, bar, fish, lo=0.0, hi=1.0):
        self.obs = [o for o in self.obs if o[0] >= t - max(self.vel_window, 0.3)] + [(t, bar, fish)]
        vel, fish_vel = self._estimate(t)
        dt = self.step

        p, v = bar, vel
        for i in range(max(0, round(self.lag / dt))):
            p, v, _ = self._advance(p, v, self._sent_at(t - self.lag + i * dt), lo, hi)

        best, best_cost = 0.0, None
        for u in self.candidates:
            pp, vv, cost = p, v, 0.0
            for k in range(max(1, round(self.horizon / dt))):
                pp, vv, hit_end = self._advance(pp, vv, u, lo, hi)
                target = min(hi, max(lo, fish + self.fish_lead * fish_vel * (self.lag + (k + 1) * dt)))
                cost += (pp - target) ** 2 + (0.02 if hit_end else 0.0)
            if best_cost is None or cost < best_cost:
                best, best_cost = u, cost

        self.sent_t.append(t)
        self.sent_u.append(best)
        keep = bisect.bisect_left(self.sent_t, t - self.lag - 0.5)
        del self.sent_t[:keep], self.sent_u[:keep]
        return best * 100.0


class PWM(threading.Thread):
    def __init__(self, mouse, period=0.12, min_duty=3.0, max_duty=97.0):
        super().__init__(daemon=True)
        self.mouse = mouse
        self.period = period
        self.min_duty = min_duty
        self.max_duty = max_duty
        self._duty = 0.0
        self._enabled = False
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._t0 = time.perf_counter()

    def set_duty(self, duty):
        with self._lock:
            self._duty = duty

    def enable(self, on):
        with self._lock:
            if on and not self._enabled:
                self._t0 = time.perf_counter()
            self._enabled = on
        if not on:
            self.mouse.left(False)

    def stop(self):
        self.enable(False)
        self._stop.set()

    def run(self):
        while not self._stop.is_set():
            with self._lock:
                on, duty, t0 = self._enabled, self._duty, self._t0
            if not on:
                time.sleep(0.005)
                continue
            if duty <= self.min_duty:
                want = False
            elif duty >= self.max_duty:
                want = True
            else:
                want = (time.perf_counter() - t0) % self.period < self.period * duty / 100.0
            with self._lock:
                if self._enabled:
                    self.mouse.left(want)
            time.sleep(0.002)
