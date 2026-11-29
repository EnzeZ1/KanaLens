"""Small Windows adapters; no keyboard hooks, injection, or admin privileges.

Call ``enable_dpi_awareness`` before constructing QApplication.  Keep a
WindowsHotkeys instance alive while the application's event loop is running.
All register/close operations must be performed on the Qt GUI thread.

References:
https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-registerhotkey
https://doc.qt.io/qtforpython-6/PySide6/QtCore/QAbstractNativeEventFilter.html
https://doc.qt.io/qt-6/highdpi.html
"""

from __future__ import annotations

import ctypes
import sys
from typing import Any

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal


WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
CAPTURE_ID = 1001
QUICK_ID = 1002


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class _MSG(ctypes.Structure):
    # Fixed-width Win32 integers and pointer-sized WPARAM/LPARAM are essential
    # on 64-bit Windows.  Python's c_long is not a portable Windows LONG.
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint32),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", ctypes.c_uint32),
        ("pt", _POINT),
        ("lPrivate", ctypes.c_uint32),
    ]


def enable_dpi_awareness() -> bool:
    """Best-effort per-monitor DPI setup, harmless outside Windows.

    A manifest or Qt may already have established the process awareness.
    Access-denied in that case is normal and is not a fatal startup error.
    Qt 6 itself also defaults to Per-Monitor DPI Aware V2 on Windows.
    """
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        try:
            set_context = user32.SetProcessDpiAwarenessContext
            set_context.argtypes = [ctypes.c_void_p]
            set_context.restype = ctypes.c_int32
            if set_context(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
                return True
            if ctypes.get_last_error() == 5:  # Already set by a manifest/API.
                return True
        except AttributeError:
            pass
        try:
            shcore = ctypes.WinDLL("shcore", use_last_error=True)
            set_awareness = shcore.SetProcessDpiAwareness
            set_awareness.argtypes = [ctypes.c_int]
            set_awareness.restype = ctypes.c_int32
            result = set_awareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
            if result == 0 or (result & 0xFFFFFFFF) == 0x80070005:
                return True
        except (AttributeError, OSError):
            pass
        set_aware = user32.SetProcessDPIAware
        set_aware.argtypes = []
        set_aware.restype = ctypes.c_int32
        return bool(set_aware())
    except (AttributeError, OSError):
        return False


# A descriptive alias is convenient for alternate application entry points.
set_dpi_awareness = enable_dpi_awareness


class _NativeHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, owner: "WindowsHotkeys") -> None:
        super().__init__()
        self.owner = owner

    def nativeEventFilter(self, event_type: Any, message: Any) -> tuple[bool, int]:
        # RegisterHotKey(NULL, ...) produces dispatcher messages; checking only
        # windows_generic_MSG silently loses registered global hotkeys.
        if bytes(event_type) not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return False, 0
        try:
            pointer = int(message)
        except (TypeError, ValueError):
            return False, 0
        if not pointer:
            return False, 0
        msg = _MSG.from_address(pointer)
        if msg.message == WM_HOTKEY and int(msg.wParam) in self.owner.registered:
            if int(msg.wParam) == CAPTURE_ID:
                self.owner.capture_requested.emit()
            elif int(msg.wParam) == QUICK_ID:
                self.owner.quick_requested.emit()
            return True, 0
        return False, 0


class WindowsHotkeys(QObject):
    """Register Ctrl+Alt+Q (selection) and optional Ctrl+Alt+W (quick capture).

    ``register()`` returns whether the selection shortcut was registered.
    Individual failures are reported in ``errors`` and ``status_message``.
    Registration failure never prevents the GUI's own buttons from working.
    """

    capture_requested = Signal()
    quick_requested = Signal()

    def __init__(self, parent: QObject | None = None, enable_quick: bool = True) -> None:
        super().__init__(parent)
        self.enable_quick = enable_quick
        self.registered: dict[int, str] = {}
        self.errors: list[str] = []
        self.status_message = "尚未注册快捷键。"
        self._user32: Any = None
        self._filter = _NativeHotkeyFilter(self)
        self._application: QCoreApplication | None = None
        self._installed = False
        self._quit_connected = False

    @property
    def capture_registered(self) -> bool:
        return CAPTURE_ID in self.registered

    @property
    def quick_registered(self) -> bool:
        return QUICK_ID in self.registered

    def register(self) -> bool:
        """Call once after QApplication is created, on its GUI thread."""
        self.errors.clear()
        if sys.platform != "win32":
            self.status_message = "全局快捷键仅支持 Windows；请使用窗口内的框选按钮。"
            return False
        app = QCoreApplication.instance()
        if app is None:
            self.status_message = "请先创建应用窗口，再注册快捷键。"
            self.errors.append(self.status_message)
            return False
        try:
            if self._user32 is None:
                self._user32 = ctypes.WinDLL("user32", use_last_error=True)
                self._user32.RegisterHotKey.argtypes = [
                    ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.c_uint32
                ]
                self._user32.RegisterHotKey.restype = ctypes.c_int32
                self._user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
                self._user32.UnregisterHotKey.restype = ctypes.c_int32
            if not self._installed:
                app.installNativeEventFilter(self._filter)
                self._application = app
                self._installed = True
            if not self._quit_connected:
                app.aboutToQuit.connect(self.close)
                self._quit_connected = True
            shortcuts = [(CAPTURE_ID, ord("Q"), "Ctrl+Alt+Q")]
            if self.enable_quick:
                shortcuts.append((QUICK_ID, ord("W"), "Ctrl+Alt+W"))
            for identifier, virtual_key, label in shortcuts:
                if identifier in self.registered:
                    continue
                if self._user32.RegisterHotKey(
                    None, identifier, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, virtual_key
                ):
                    self.registered[identifier] = label
                else:
                    code = ctypes.get_last_error()
                    self.errors.append(
                        f"{label} 注册失败（Windows 错误 {code}），可能被其他程序占用；"
                        "仍可使用窗口按钮。"
                    )
        except (AttributeError, OSError, RuntimeError) as exc:
            self.errors.append(f"无法启用全局快捷键：{exc}。仍可使用窗口按钮。")
        ready = "、".join(self.registered.values())
        parts = [f"快捷键已启用：{ready}。"] if ready else []
        parts.extend(self.errors)
        self.status_message = " ".join(parts) or "无法启用全局快捷键；请使用窗口按钮。"
        return self.capture_registered

    def close(self) -> None:
        """Release registered shortcuts and the native event filter, idempotently."""
        if self._user32 is not None:
            for identifier in tuple(self.registered):
                try:
                    self._user32.UnregisterHotKey(None, identifier)
                except (AttributeError, OSError):
                    pass
        self.registered.clear()
        if self._installed and self._application is not None:
            try:
                self._application.removeNativeEventFilter(self._filter)
            except RuntimeError:  # Qt may already have torn down QApplication.
                pass
        self._installed = False
        self._application = None
