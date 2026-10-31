from dataclasses import dataclass

import cv2
import numpy as np

WHITE, LANE, OTHER, HANDLE = 0, 1, 2, 3


@dataclass
class Lane:
    x0: float
    y0: float
    ux: float
    uy: float
    width: float

    @property
    def nx(self):
        return -self.uy

    @property
    def ny(self):
        return self.ux

    def to_screen(self, s, c=0.0):
        return self.x0 + self.ux * s + self.nx * c, self.y0 + self.uy * s + self.ny * c

    def samples(self, s, offsets):
        s = np.asarray(s, np.float64)[:, None]
        c = np.asarray(offsets, np.float64)[None, :]
        return self.x0 + self.ux * s + self.nx * c, self.y0 + self.uy * s + self.ny * c

    @property
    def angle_deg(self):
        return float(np.degrees(np.arctan2(self.ux, -self.uy)))


@dataclass
class Measurement:
    found: bool = False
    lane: Lane = None
    bar_lo: float = 0.0
    bar_hi: float = 0.0
    track_lo: float = 0.0
    track_hi: float = 0.0
    fish_found: bool = False
    fish: float = 0.0
    progress: float = -1.0
    meter_offset: float = 0.0
    inferred: bool = False

    @property
    def bar_center(self):
        return (self.bar_lo + self.bar_hi) / 2

    @property
    def track_len(self):
        return self.track_hi - self.track_lo

    def norm(self, s):
        return (s - self.track_lo) / max(self.track_len, 1.0)

    def screen_y(self, s):
        return self.lane.to_screen(s)[1]


def _sample(hsv, xs, ys):
    h, w = hsv.shape[:2]
    xi = np.clip(np.rint(xs).astype(np.int32), 0, w - 1)
    yi = np.clip(np.rint(ys).astype(np.int32), 0, h - 1)
    inside = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
    return hsv[yi, xi].astype(np.int16), inside


def _runs(flags, max_gap=2):
    runs, start, last, gap = [], None, 0, 0
    for i, f in enumerate(flags):
        if f:
            if start is None:
                start = i
            last, gap = i, 0
        elif start is not None:
            gap += 1
            if gap > max_gap:
                runs.append((start, last))
                start = None
    if start is not None:
        runs.append((start, last))
    return runs


class Detector:
    def __init__(self, cfg):
        self.d = cfg["detect"]
        w = self.d["white"]
        self.white_min_v = w["min_v"]
        self.white_levels = (w["max_s"], w["tinted_max_s"])

    def _white_mask(self, hsv, max_s):
        m = cv2.inRange(hsv, np.array((0, 0, self.white_min_v), np.uint8), np.array((179, max_s, 255), np.uint8))
        h, w = m.shape
        for fx0, fy0, fx1, fy1 in self.d["ignore_rects"]:
            m[int(fy0 * h):int(fy1 * h), int(fx0 * w):int(fx1 * w)] = 0
        return m

    def _in_ignored(self, xs, ys, shape):
        h, w = shape[:2]
        hit = np.zeros(np.shape(xs), bool)
        for fx0, fy0, fx1, fy1 in self.d["ignore_rects"]:
            hit |= (xs >= fx0 * w) & (xs < fx1 * w) & (ys >= fy0 * h) & (ys < fy1 * h)
        return hit


    def bite(self, frame):
        b = self.d["bite"]
        h, w = frame.shape[:2]
        fx0, fy0, fx1, fy1 = b["roi"]
        x0, y0, x1, y1 = int(fx0 * w), int(fy0 * h), int(fx1 * w), int(fy1 * h)
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = self._white_mask(hsv, self.white_levels[1])[y0:y1, x0:x1]
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((b["open_px"], b["open_px"]), np.uint8))
        n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
        blobs = [tuple(int(v) for v in stats[k]) for k in range(1, n) if stats[k][4] >= b["min_dot_area"]]

        best = None
        for x, y, bw, bh, area in blobs:
            if area < b["min_area"] or bh < b["min_aspect"] * bw or area < b["min_fill"] * bw * bh:
                continue
            cx = x + bw / 2
            for dx, dy, dw, dh, da in blobs:
                gap = dy - (y + bh)
                if (-2 <= gap <= b["max_dot_gap"] * bh and abs(dx + dw / 2 - cx) <= 0.5 * bw
                        and 0.4 * bw <= dw <= 1.4 * bw and dh <= 1.3 * dw and da >= b["min_fill"] * dw * dh):
                    if best is None or area > best[4]:
                        best = (x + x0, y + y0, bw, bh, area)
                    break

        biggest = max(blobs, key=lambda t: t[4]) if blobs else None
        return {
            "found": best is not None,
            "area": best[4] if best else 0,
            "box": best[:4] if best else None,
            "roi": (x0, y0, x1, y1),
            "biggest": None if biggest is None else
            f"{biggest[2]}x{biggest[3]} area {biggest[4]} at ({biggest[0] + x0},{biggest[1] + y0})",
        }

    def line_state(self, frame):
        c = self.d["line"]
        h, w = frame.shape[:2]
        hsv = cv2.cvtColor(frame[:, int(c["x"][0] * w):int(c["x"][1] * w)], cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array((c["h"][0], c["s"][0], c["min_v"]), np.uint8),
                           np.array((c["h"][1], c["s"][1], 255), np.uint8))
        px = np.count_nonzero(mask, axis=1)
        thin = (px > 0) & (px <= c["max_px"])

        def rows(span):
            return int(np.count_nonzero(thin[int(span[0] * h):int(span[1] * h)]))

        if rows(c["below"]) >= c["min_cast_rows"]:
            return "cast"
        if rows(c["near"]) < c["min_near_rows"] or rows(c["above"]) > c["max_above_rows"]:
            return None
        return "idle"


    def _bar_pieces(self, white):
        L = self.d["lane"]
        n, labels, stats, _ = cv2.connectedComponentsWithStats(white)
        pieces = []
        for k in range(1, n):
            x, y, w, h, area = stats[k]
            if area < L["min_area"] or max(w, h) < L["min_len"] or area / max(w, h) > L["max_width"] * 1.5:
                continue
            ys, xs = np.nonzero(labels[y:y + h, x:x + w] == k)
            pts = np.column_stack([xs + x, ys + y]).astype(np.float32)
            (cx, cy), (rw, rh), _ = cv2.minAreaRect(pts)
            length, thick = max(rw, rh), max(1.0, min(rw, rh))
            if not L["min_width"] <= thick <= L["max_width"] or length < L["min_len"]:
                continue
            vx, vy, _, _ = cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
            if vy > 0:
                vx, vy = -vx, -vy
            short = length < 20
            if not short and abs(np.degrees(np.arctan2(vx, -vy))) > L["max_tilt_deg"]:
                continue
            pieces.append({"pts": pts, "cx": cx, "cy": cy, "vx": vx, "vy": vy,
                           "len": length, "thick": thick, "area": area, "short": short})
        return pieces

    def _pick_bar(self, pieces, prev):
        L = self.d["lane"]
        longs = [p for p in pieces if not p["short"]]
        if not longs:
            return None

        def perp(p, ref):
            return abs((p["cx"] - ref["cx"]) * -ref["vy"] + (p["cy"] - ref["cy"]) * ref["vx"])

        if prev is not None and prev.found:
            ref = {"cx": prev.lane.x0, "cy": prev.lane.y0, "vx": prev.lane.ux, "vy": prev.lane.uy}
            anchor = min(longs, key=lambda p: perp(p, ref) + 0.2 * np.hypot(p["cx"] - ref["cx"], p["cy"] - ref["cy"]))
            along = (anchor["cx"] - ref["cx"]) * ref["vx"] + (anchor["cy"] - ref["cy"]) * ref["vy"]
            if (perp(anchor, ref) > L["stay_perp_px"]
                    or not prev.track_lo - L["stay_margin_px"] <= along <= prev.track_hi + L["stay_margin_px"]):
                return None
        else:
            anchor = max(longs, key=lambda p: p["area"])

        def gap_along(p):
            t = (p["cx"] - anchor["cx"]) * anchor["vx"] + (p["cy"] - anchor["cy"]) * anchor["vy"]
            return abs(t) - (p["len"] + anchor["len"]) / 2

        def joins(p):
            if p["short"]:
                return perp(p, anchor) <= 2.5 and gap_along(p) <= L["fish_max_len"]
            return (perp(p, anchor) <= max(3.0, anchor["thick"])
                    and abs(p["vx"] * anchor["vx"] + p["vy"] * anchor["vy"]) > np.cos(np.radians(12))
                    and gap_along(p) <= L["max_gap_px"])

        return [p for p in pieces if p is anchor or joins(p)]

    def measure(self, frame, prev=None):
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        for max_s in self.white_levels:
            m = self._measure(hsv, prev, max_s)
            if m.found:
                return m
        return m

    def _measure(self, hsv, prev, white_max_s):
        L = self.d["lane"]
        white = self._white_mask(hsv, white_max_s)
        group = self._pick_bar(self._bar_pieces(white), prev)
        if not group:
            return Measurement()

        pts = np.vstack([p["pts"] for p in group])
        vx, vy, x0, y0 = cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
        if vy > 0:
            vx, vy = -vx, -vy
        m = Measurement(found=True)
        m.lane = Lane(float(x0), float(y0), float(vx), float(vy), float(np.median([p["thick"] for p in group])))
        s = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        m.bar_lo, m.bar_hi = float(np.percentile(s, 0.5)), float(np.percentile(s, 99.5))
        self._extend_bar(white, m)

        self._walk(hsv, m, prev, white_max_s)
        if m.track_len < L["min_track_px"]:
            return Measurement()
        self._read_meter(hsv, m)
        tracking = prev is not None and prev.found
        if not tracking and self._bar_frac(m) > L["max_first_ratio"]:
            return Measurement()
        if m.progress < 0 and not tracking and not self._rod_shaped(m):
            return Measurement()
        return m

    def _extend_bar(self, white, m):
        L = self.d["lane"]
        w = m.lane.width
        h, wd = white.shape

        def is_white(s, offsets):
            xs, ys = m.lane.samples([s], offsets)
            xi, yi = np.rint(xs).astype(int), np.rint(ys).astype(int)
            ok = (xi >= 0) & (xi < wd) & (yi >= 0) & (yi < h)
            return ok.all() and bool(white[yi, xi].any())

        def grow(start, step):
            end, gap, s = start, 0, start
            while gap <= L["fish_max_len"] and abs(s - start) <= L["max_track_px"]:
                s += step
                if is_white(s, [-0.25 * w, 0.0, 0.25 * w]) and not is_white(s, [-L["side_px"] * w, L["side_px"] * w]):
                    end, gap = s, 0
                else:
                    gap += 1
            return end

        m.bar_hi = grow(m.bar_hi, 1.0)
        m.bar_lo = grow(m.bar_lo, -1.0)

    @staticmethod
    def _bar_frac(m):
        return (m.bar_hi - m.bar_lo) / max(m.track_len, 1.0)

    def _rod_shaped(self, m):
        L = self.d["lane"]
        if m.inferred and not (L["inferred_with_fish"] and m.fish_found):
            return False
        return L["bar_range"][0] <= self._bar_frac(m) <= L["bar_range"][1]

    def _classify(self, px, white_max_s):
        L = self.d["lane"]
        h, s, v = px[..., 0], px[..., 1], px[..., 2]
        white = (s <= white_max_s) & (v >= self.white_min_v)
        lane = ((v <= L["dark_max_v"]) & (s <= L["dark_max_s"]) & (s > L["dark_min_s"])
                & (h >= L["dark_h"][0]) & (h <= L["dark_h"][1]))
        handle = (h >= L["handle_h"][0]) & (h <= L["handle_h"][1]) & (s >= L["handle_min_s"])
        return np.where(white, WHITE, np.where(lane, LANE, np.where(handle, HANDLE, OTHER)))

    def _walk(self, hsv, m, prev, white_max_s):
        L = self.d["lane"]
        lane = m.lane
        s = np.arange(m.bar_lo - L["max_track_px"], m.bar_hi + L["max_track_px"] + 1, 1.0)
        xs, ys = lane.samples(s, np.array([-0.25, 0.0, 0.25]) * lane.width)
        px, inside = _sample(hsv, xs, ys)
        inside &= ~self._in_ignored(xs, ys, hsv.shape)
        cls = self._classify(px, white_max_s)

        wide = L["handle_wide"] * lane.width
        wpx, _ = _sample(hsv, *lane.samples(s, [-wide, wide]))
        is_handle = (self._classify(wpx, white_max_s) == HANDLE).any(axis=1)
        cls = np.where((cls == HANDLE) & ~is_handle[:, None], OTHER, cls)

        off_bar = (s < m.bar_lo - 2) | (s > m.bar_hi + 2)
        cls = np.where((cls == WHITE) & off_bar[:, None], OTHER, cls)

        eo = np.asarray(L["edge_offsets"]) * lane.width
        epx, _ = _sample(hsv, *lane.samples(s, np.concatenate([-eo, eo])))
        edged = ((epx[..., 0] >= L["edge_h"][0]) & (epx[..., 0] <= L["edge_h"][1])
                 & (epx[..., 1] >= L["edge_min_s"]) & (epx[..., 2] >= L["edge_min_v"])).any(axis=1)
        off_lane = (cls[:, 1] == OTHER) | ~inside.all(axis=1) | ~edged
        max_run = L["fish_max_len"]

        def walk(i, step):
            run = 0
            while 0 <= i < len(s):
                run = run + 1 if off_lane[i] else 0
                if run > max_run:
                    return i - step * run
                i += step
            return i - step * (run + 1)

        hi = walk(int(np.searchsorted(s, m.bar_hi)), +1)
        lo = walk(int(np.searchsorted(s, m.bar_lo)), -1)
        lo, hi = self._unstick(s, m, prev, lo, hi)
        lo, hi = self._hold_ends(s, m, prev, lo, hi)
        lit = self._lit(px[:, 1]) | self._glow(px[:, 1])
        cls = np.where(lit[:, None] & (cls == OTHER), LANE, cls)
        m.track_lo, m.track_hi = float(s[lo]), float(s[hi])

        fishy = (cls == OTHER).all(axis=1)[lo:hi + 1]
        hue, sat, val = px[:, 1, 0], px[:, 1, 1], px[:, 1, 2]
        visible = (val >= L["fish_min_v"]) | ((sat <= L["grey_max_s"]) & (val >= L["grey_min_v"]))
        shine = ((hue >= L["shine_h"][0]) & (hue <= L["shine_h"][1]) & (sat >= L["shine_s"][0])
                 & (sat <= L["shine_s"][1]) & (val >= L["shine_min_v"]))
        bright = (visible & ~shine)[lo:hi + 1] & fishy

        prev_xy = None
        if prev is not None and prev.found and prev.fish_found:
            prev_xy = prev.lane.to_screen(prev.fish)

        xs_c, ys_c = lane.to_screen(s)
        off_reticle = np.hypot(xs_c - hsv.shape[1] / 2, ys_c - hsv.shape[0] / 2) > L["reticle_px"]
        best = None
        for a, b in _runs(fishy):
            rows, bright_rows = int(fishy[a:b + 1].sum()), int(bright[a:b + 1].sum())
            if rows < L["fish_min_rows"] or bright_rows < L["fish_min_bright_rows"] or b - a + 1 > max_run:
                continue
            run = px[lo + a:lo + b + 1]
            mid_h = np.median(run[..., 0])
            if (L["glow_h"][0] <= mid_h <= L["glow_h"][1] and np.median(run[..., 2]) >= L["glow_min_v"]
                    and np.mean(np.abs(run[..., 0] - mid_h) <= L["flat_hue"]) >= L["flat_frac"]):
                continue
            if (off_reticle[lo + a:lo + b + 1].sum() < L["fish_min_rows"]
                    and np.median(sat[lo + a:lo + b + 1]) <= L["grey_max_s"]):
                continue
            x, y = lane.to_screen(s[lo + (a + b) // 2])
            near = prev_xy is not None and bool(np.hypot(x - prev_xy[0], y - prev_xy[1]) <= L["fish_jump_px"])
            margin = L["end_margin_px"]
            key = (near, a > margin and b < len(fishy) - 1 - margin, bright_rows, rows)
            if best is None or key > best[0]:
                best = (key, a, b)
        if best:
            m.fish_found = True
            m.fish = float(s[lo + (best[1] + best[2]) // 2])
            return
        on_bar = (s >= m.bar_lo) & (s <= m.bar_hi)
        gaps = [(a, b) for a, b in _runs(on_bar & (cls[:, 1] != WHITE), 1)
                if L["fish_min_rows"] <= b - a + 1 <= max_run and cls[a - 1, 1] == WHITE and cls[b + 1, 1] == WHITE]
        if gaps:
            a, b = max(gaps, key=lambda g: g[1] - g[0])
            m.fish_found = True
            m.fish = float(s[(a + b) // 2])

    def _unstick(self, s, m, prev, lo, hi):
        L = self.d["lane"]
        stuck_lo = s[lo] >= m.bar_lo - L["stuck_px"]
        stuck_hi = s[hi] <= m.bar_hi + L["stuck_px"]
        if stuck_lo == stuck_hi:
            return lo, hi
        m.inferred = True
        tip = m.bar_lo if stuck_lo else m.bar_hi
        end = m.bar_center
        if prev is not None and prev.found:
            x, y = prev.lane.to_screen(prev.track_lo if stuck_lo else prev.track_hi)
            held = (x - m.lane.x0) * m.lane.ux + (y - m.lane.y0) * m.lane.uy
            end = min(max(held, min(tip, end)), max(tip, end))
        i = int(np.clip(np.searchsorted(s, end), 0, len(s) - 1))
        return (i, hi) if stuck_lo else (lo, i)

    def _hold_ends(self, s, m, prev, lo, hi):
        L = self.d["lane"]
        if prev is None or not prev.found:
            return lo, hi
        if (m.bar_hi - m.bar_lo) / max(s[hi] - s[lo], 1.0) <= L["bar_range"][1]:
            return lo, hi

        def project(sp):
            x, y = prev.lane.to_screen(sp)
            return (x - m.lane.x0) * m.lane.ux + (y - m.lane.y0) * m.lane.uy

        p_lo, p_hi = project(prev.track_lo), project(prev.track_hi)
        short_lo = s[lo] > p_lo + L["hold_px"]
        short_hi = s[hi] < p_hi - L["hold_px"]
        if short_lo and short_hi:
            new_lo, new_hi = p_lo, p_hi
        elif short_lo:
            new_lo, new_hi = s[hi] - (p_hi - p_lo), s[hi]
        elif short_hi:
            new_lo, new_hi = s[lo], s[lo] + (p_hi - p_lo)
        else:
            return lo, hi
        m.inferred = True
        return (int(np.clip(np.searchsorted(s, new_lo), 0, len(s) - 1)),
                int(np.clip(np.searchsorted(s, new_hi), 0, len(s) - 1)))

    def _glow(self, px):
        L = self.d["lane"]
        h, s, v = px[..., 0], px[..., 1], px[..., 2]
        return (h >= L["glow_h"][0]) & (h <= L["glow_h"][1]) & (s >= L["glow_min_s"]) & (v >= L["lit_max_v"])

    def _lit(self, px):
        L = self.d["lane"]
        h, s, v = px[..., 0], px[..., 1], px[..., 2]
        return ((h >= L["lit_h"][0]) & (h <= L["lit_h"][1]) & (s >= L["lit_s"][0]) & (s <= L["lit_s"][1])
                & (v > L["dark_max_v"]) & (v < L["lit_max_v"]))

    def _read_meter(self, hsv, m):
        P = self.d["meter"]
        s = np.arange(m.track_lo, m.track_hi + 1, 1.0)
        if len(s) < 10:
            return
        offsets = np.arange(P["search_from_px"], P["search_to_px"] + 1, 1.0)
        xs, ys = m.lane.samples(s, offsets)
        px, inside = _sample(hsv, xs.T, ys.T)
        h, sat, val = px[..., 0], px[..., 1], px[..., 2]
        green = (h >= P["green_h"][0]) & (h <= P["green_h"][1]) & (sat >= P["green_min_s"]) & (val >= P["green_min_v"]) & inside
        greyish = (sat <= P["bg_max_s"]) | ((h >= P["bg_tinted_h"][0]) & (h <= P["bg_tinted_h"][1])
                                            & (sat <= P["bg_tinted_max_s"]))
        bg = greyish & (val >= P["bg_v"][0]) & (val <= P["bg_v"][1]) & inside
        score = (green | bg).sum(axis=1)
        j = int(np.argmax(score))
        if score[j] < P["min_rows"]:
            return
        cols = [k for k in (j - 1, j, j + 1) if 0 <= k < len(offsets)]
        g = green[cols].any(axis=0)
        b = bg[cols].any(axis=0) & ~g
        cover = (g.sum() + b.sum()) / len(s)
        real = cover >= P["min_cover"] or (g.sum() >= 2 and cover >= P["min_cover_with_green"])
        if g.sum() + b.sum() >= P["min_rows"] and real:
            m.progress = float(g.sum() / (g.sum() + b.sum()))
            m.meter_offset = float(offsets[j])


def draw_overlay(img, meas=None, bite=None, lines=(), duty=None):
    out = img.copy()
    if bite:
        x0, y0, x1, y1 = bite["roi"]
        cv2.rectangle(out, (x0, y0), (x1, y1), (0, 0, 255) if bite["found"] else (128, 128, 128), 1)
        if bite["box"]:
            bx, by, bw, bh = bite["box"]
            cv2.rectangle(out, (bx - 2, by - 2), (bx + bw + 2, by + bh + 2), (0, 0, 255), 2)
    if meas is not None and meas.found:
        lane, w = meas.lane, meas.lane.width

        def pt(s, c=0.0):
            x, y = lane.to_screen(s, c)
            return int(round(x)), int(round(y))

        for c in (-w, w):
            cv2.line(out, pt(meas.track_lo, c), pt(meas.track_hi, c), (255, 255, 0), 1)
        for s in (meas.track_lo, meas.track_hi):
            cv2.line(out, pt(s, -w), pt(s, w), (255, 255, 0), 1)
        cv2.line(out, pt(meas.bar_lo, w * 1.6), pt(meas.bar_hi, w * 1.6), (0, 255, 0), 2)
        if meas.fish_found:
            cv2.circle(out, pt(meas.fish), int(w * 1.4), (0, 140, 255), 2)
        if meas.progress >= 0:
            o, top = meas.meter_offset, meas.track_lo + meas.progress * meas.track_len
            cv2.line(out, pt(meas.track_lo, o - 4), pt(meas.track_lo, o + 4), (255, 0, 255), 1)
            cv2.line(out, pt(top, o - 4), pt(top, o + 4), (255, 0, 255), 2)
    y = 18
    for text in lines:
        cv2.putText(out, text, (6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(out, text, (6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        y += 18
    if duty is not None:
        h, w = out.shape[:2]
        cv2.rectangle(out, (w - 16, h - 106), (w - 6, h - 6), (80, 80, 80), 1)
        cv2.rectangle(out, (w - 16, h - 6 - int(duty)), (w - 6, h - 6), (0, 200, 255), -1)
    return out
