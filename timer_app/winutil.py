"""Small Windows helpers: DPI awareness and the usable screen area (above the taskbar)."""
from __future__ import annotations

import sys


def enable_dpi_awareness() -> None:
    """Make Tk use real pixels so text stays sharp and sizes match Windows display scaling."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def work_area(root) -> tuple[int, int, int, int]:
    """Return (left, top, right, bottom) of the screen area not covered by the taskbar."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        SPI_GETWORKAREA = 0x0030
        if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()
