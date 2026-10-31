import time

from .common import LOG_DIR

HEADER = ("t,found,fish_found,fish_y,bar_top_y,bar_bot_y,track_top_y,track_bot_y,"
          "track_len,duty,mouse_down,progress\n")


class RoundLog:
    def __init__(self, prefix):
        folder = LOG_DIR / "fishing"
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / time.strftime(f"{prefix}-%Y%m%d-%H%M%S.csv")
        self.file = open(self.path, "w", encoding="utf-8")
        self.file.write(HEADER)

    def frame(self, t, m, duty, held):
        duty = "" if duty is None else f"{duty:.1f}"
        if not m.found:
            self.file.write(f"{t:.4f},0,0,,,,,,,{duty},{int(held)},\n")
            return
        fish = f"{m.screen_y(m.fish):.1f}" if m.fish_found else ""
        self.file.write(f"{t:.4f},1,{int(m.fish_found)},{fish},{m.screen_y(m.bar_hi):.1f},"
                        f"{m.screen_y(m.bar_lo):.1f},{m.screen_y(m.track_hi):.1f},"
                        f"{m.screen_y(m.track_lo):.1f},{m.track_len:.1f},{duty},{int(held)},"
                        f"{m.progress:.3f}\n")

    def close(self):
        self.file.close()
