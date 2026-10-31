import sys

if sys.platform == "win32":
    from .capture import Grabber
    from .winutil import (Hotkeys, Mouse, center_cursor, client_rect_screen, find_window, is_elevated,
                          is_foreground, lock_client_size, move_mouse, move_window, send_scancode,
                          set_dpi_aware, visible_rect, window_alive, window_pid)
else:
    from .xutil import (Grabber, Hotkeys, Mouse, center_cursor, client_rect_screen, find_window, is_elevated,
                        is_foreground, lock_client_size, move_mouse, move_window, send_scancode,
                        set_dpi_aware, visible_rect, window_alive, window_pid)
