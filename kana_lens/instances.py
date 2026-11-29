"""Read-only lookup of known Kana Lens top-level windows on Windows.

This is a startup convenience, not an atomic single-instance lock. It neither
enumerates processes nor sends messages to, closes, or terminates any window.
"""

from __future__ import annotations

import ctypes
import os
import sys

from . import __version__


LEGACY_WINDOW_TITLE = "Kana Lens · 游戏日语小助手"
DRAG_SELECTION_WINDOW_TITLE = "Kana Lens v0.1.3 · 拖框版"
CURRENT_WINDOW_TITLE = f"Kana Lens v{__version__}"


def find_existing_instances(current_title: str = CURRENT_WINDOW_TITLE) -> list[str]:
    """Return known window titles owned by another process, or an empty list.

    Call before creating this application's main window. Hidden top-level
    windows are included by FindWindowW, so a panel minimized to the tray can
    still be found. Unavailable Windows APIs are treated as no match.
    """
    if sys.platform != "win32":
        return []
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.GetWindowThreadProcessId.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)
        ]
        user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
    except (AttributeError, OSError):
        return []

    current_pid = os.getpid()
    found: list[str] = []
    seen_handles: set[int] = set()
    # An empty title must never turn this into an unrestricted window lookup.
    titles = dict.fromkeys(
        title for title in (LEGACY_WINDOW_TITLE, DRAG_SELECTION_WINDOW_TITLE, current_title)
        if title
    )
    for title in titles:
        try:
            handle = user32.FindWindowW(None, title)
            if not handle or handle in seen_handles:
                continue
            seen_handles.add(handle)
            pid = ctypes.c_uint32()
            thread_id = user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            if thread_id and pid.value and pid.value != current_pid:
                found.append(title)
        except (AttributeError, OSError):
            # The other window can disappear between the two read-only calls.
            continue
    return found
