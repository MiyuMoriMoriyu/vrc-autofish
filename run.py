import ctypes
import logging
import tkinter as tk

from fishbot import system
from fishbot.bot import Bot
from fishbot.common import load_config, save_setting, setup_logging

BG = "#1b1428"
CARD = "#261c3a"
BORDER = "#352a4d"
ACCENT = "#b48cff"
TEXT = "#ece6ff"
MUTED = "#9486b8"
GOOD = "#7ee0b5"
BAD = "#ff8fa8"

STATE_COLORS = {"PAUSED": MUTED, "FISHING": GOOD, "WAITING": ACCENT, "RESULT": GOOD}

FONT = "Segoe UI"
DOCK_GAP = 6


def _round_corners(root):
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        pref = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass


class StatusWindow:
    def __init__(self, root, hotkeys, limits, sell, timing, on_close, on_move):
        self.root = root
        self.on_move = on_move
        root.title("Fish Bot")
        root.configure(bg=BG)
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.geometry("+60+60")

        outer = tk.Frame(root, bg=BG, padx=16, pady=12, highlightthickness=1, highlightbackground=BORDER)
        outer.pack(fill="both")

        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x")
        tk.Label(header, text="Fish Bot", bg=BG, fg=TEXT, font=(FONT, 17, "bold")).pack(side="left")
        close = tk.Label(header, text="×", bg=BG, fg=MUTED, font=(FONT, 14), cursor="hand2")
        close.pack(side="right", padx=(10, 0))
        close.bind("<Button-1>", lambda e: on_close())
        close.bind("<Enter>", lambda e: close.config(fg=TEXT))
        close.bind("<Leave>", lambda e: close.config(fg=MUTED))
        self.state = tk.Label(header, bg=CARD, fg=MUTED, font=(FONT, 9, "bold"), padx=8, pady=2)
        self.state.pack(side="right")

        card = tk.Frame(outer, bg=CARD, padx=12, pady=10)
        card.pack(fill="x", pady=(10, 0))
        self.values = {}
        stats = (("catches", "Caught", GOOD), ("misses", "Missed", BAD), ("fps", "FPS", TEXT),
                 ("timeouts", "No bite", TEXT), ("no_minigame", "No game", TEXT), ("duty", "Hold", TEXT))
        for i, (key, label, color) in enumerate(stats):
            cell = tk.Frame(card, bg=CARD)
            cell.grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 18), pady=2)
            value = tk.Label(cell, text="0", bg=CARD, fg=color, font=(FONT, 15, "bold"), anchor="w")
            value.pack(anchor="w")
            tk.Label(cell, text=label, bg=CARD, fg=MUTED, font=(FONT, 8), anchor="w").pack(anchor="w")
            self.values[key] = value

        self._toggle_row(outer, f"Stop at {limits['max_catches']} caught", limits, "catch_limit_on", 10)
        self._toggle_row(outer, f"Auto sell every {sell['every']} caught", sell, "auto_sell_on", 6)
        self._number_row(outer, "Attraction rate", timing, "attraction_rate", 6)

        self.note = tk.Label(outer, text="", bg=BG, fg=MUTED, font=(FONT, 9), anchor="w", justify="left",
                             wraplength=260)
        self.note.pack(fill="x", pady=(10, 0))
        tk.Label(outer, text=f"{hotkeys['toggle']}  start / pause      {hotkeys['quit']}  quit",
                 bg=BG, fg=MUTED, font=(FONT, 8)).pack(anchor="w", pady=(6, 0))

        root.bind_all("<ButtonPress-1>", self._drag_start, add="+")
        root.bind_all("<B1-Motion>", self._drag_move, add="+")
        root.bind_all("<ButtonRelease-1>", lambda e: on_move(), add="+")
        self._drag = (0, 0)
        self._press_pos = None
        root.update_idletasks()
        _round_corners(root)

    def _toggle_row(self, parent, text, settings, key, gap):
        row = tk.Frame(parent, bg=BG, cursor="hand2")
        row.pack(fill="x", pady=(gap, 0))
        label = tk.Label(row, text=text, bg=BG, font=(FONT, 9), anchor="w")
        label.pack(side="left")
        switch = tk.Canvas(row, width=30, height=16, bg=BG, highlightthickness=0)
        switch.pack(side="right")

        def toggle(event):
            if (self.root.winfo_x(), self.root.winfo_y()) != self._press_pos:
                return
            settings[key] = not settings[key]
            save_setting(key, settings[key])
            self._draw_switch(switch, label, settings[key])

        for widget in (row, label, switch):
            widget.bind("<ButtonRelease-1>", toggle, add="+")
        self._draw_switch(switch, label, settings[key])

    def _number_row(self, parent, text, settings, key, gap):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(gap, 0))
        tk.Label(row, text=text, bg=BG, fg=MUTED, font=(FONT, 9), anchor="w").pack(side="left")
        value = tk.StringVar(value=str(settings[key]))
        valid = (self.root.register(lambda s: s == "" or (s.isdecimal() and int(s) <= 100)), "%P")
        box = tk.Entry(row, textvariable=value, width=4, justify="center", bg=CARD, fg=TEXT,
                       insertbackground=TEXT, relief="flat", font=(FONT, 9), highlightthickness=1,
                       highlightbackground=BORDER, highlightcolor=ACCENT, validate="key", validatecommand=valid)
        box.pack(side="right")

        def changed(*_):
            if value.get():
                settings[key] = int(value.get())
                save_setting(key, settings[key])

        value.trace_add("write", changed)
        box.bind("<FocusOut>", lambda e: value.set(str(settings[key])))
        box.bind("<Return>", lambda e: self.root.focus_set())

    @staticmethod
    def _draw_switch(c, label, on):
        c.delete("all")
        fill = ACCENT if on else BORDER
        c.create_oval(1, 1, 15, 15, fill=fill, outline=fill)
        c.create_oval(15, 1, 29, 15, fill=fill, outline=fill)
        c.create_rectangle(8, 1, 22, 15, fill=fill, outline=fill)
        x = 22 if on else 8
        c.create_oval(x - 5, 3, x + 5, 13, fill=TEXT if on else MUTED, outline="")
        label.config(fg=TEXT if on else MUTED)

    def _drag_start(self, event):
        self._drag = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())
        self._press_pos = (self.root.winfo_x(), self.root.winfo_y())

    def _drag_move(self, event):
        if isinstance(event.widget, tk.Entry):
            return
        self.root.geometry(f"+{event.x_root - self._drag[0]}+{event.y_root - self._drag[1]}")
        self.root.update_idletasks()
        self.on_move()

    def bottom_left(self):
        return self.root.winfo_rootx(), self.root.winfo_rooty() + self.root.winfo_height()

    def show(self, s):
        state = s["state"]
        self.state.config(text=state.replace("_", " "), fg=STATE_COLORS.get(state, ACCENT))
        for key in ("catches", "misses", "timeouts", "no_minigame"):
            self.values[key].config(text=str(s[key]))
        self.values["fps"].config(text=f"{s['fps']:.0f}")
        self.values["duty"].config(text=f"{s['duty']:.0f}%")
        self.note.config(text=s["note"])


def dock_under(window, hwnd):
    x, y = window.bottom_left()
    left, top, _, _ = system.visible_rect(hwnd)
    if (left, top) != (x, y + DOCK_GAP):
        system.move_window(hwnd, x, y + DOCK_GAP)


def main():
    system.set_dpi_aware()
    cfg = load_config()
    logfile = setup_logging("fishbot")
    log = logging.getLogger("fishbot")
    bot = Bot(cfg)
    w = cfg["window"]

    root = tk.Tk()
    hk = cfg["hotkeys"]

    def quit_all():
        bot.quit()
        root.after(0, root.destroy)

    def dock_vrchat():
        hwnd = system.find_window(w["title"], w["class"])
        if hwnd:
            dock_under(window, hwnd)

    window = StatusWindow(root, hk, cfg["limits"], cfg["sell"], cfg["timing"], quit_all, dock_vrchat)

    keys = system.Hotkeys({hk["toggle"]: bot.toggle, hk["quit"]: quit_all}).start()
    if keys.errors:
        log.info("could not register hotkeys: %s", ", ".join(keys.errors))
        taken = " and ".join(name.split()[0] for name in keys.errors)
        verb = "is" if len(keys.errors) == 1 else "are"
        bot.stats["note"] = f"{taken} {verb} used by another program. Close it, then reopen Fish Bot."
    root.protocol("WM_DELETE_WINDOW", quit_all)
    bot.start()
    log.info("fish bot ready, log: %s", logfile)

    def refresh():
        window.show(bot.stats)
        dock_vrchat()
        if bot.quitting.is_set() and not bot.is_alive():
            root.destroy()
            return
        root.after(200, refresh)

    refresh()
    try:
        root.mainloop()
    finally:
        bot.quit()
        keys.stop()
        bot.join(2)


if __name__ == "__main__":
    main()
