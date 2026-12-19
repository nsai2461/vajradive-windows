"""Windows UI Automation & Window Management via Win32 + oleacc.dll."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_RESTORE = 9
WM_CLOSE = 0x0010


@dataclass
class WindowInfo:
    hwnd: int
    pid: int
    title: str
    process_name: str
    x: int
    y: int
    width: int
    height: int
    minimized: bool
    foreground: bool

    def to_dict(self) -> dict:
        return {
            "hwnd": self.hwnd,
            "pid": self.pid,
            "title": self.title,
            "process_name": self.process_name,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "minimized": self.minimized,
            "foreground": self.foreground,
        }


def _process_name(kernel32, pid: int) -> str:
    if not pid:
        return ""
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1]
        return ""
    finally:
        kernel32.CloseHandle(handle)


def list_windows(limit: int = 40) -> list[WindowInfo]:
    """Enumerate visible top-level application windows on Windows."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    fg = int(user32.GetForegroundWindow() or 0)
    results: list[WindowInfo] = []

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lparam):
        if len(results) >= limit:
            return False
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title:
            return True
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w <= 0 or h <= 0:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        results.append(
            WindowInfo(
                hwnd=int(hwnd),
                pid=int(pid.value),
                title=title,
                process_name=_process_name(kernel32, int(pid.value)),
                x=int(rect.left),
                y=int(rect.top),
                width=int(w),
                height=int(h),
                minimized=bool(user32.IsIconic(hwnd)),
                foreground=(int(hwnd) == fg),
            )
        )
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return results


def manage_window(hwnd: int | None = None, title_query: str | None = None, action: str = "focus") -> dict:
    """Focus, minimize, maximize, restore, or close a window by HWND or title substring."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    target = hwnd
    matched_title = ""
    if target is None and title_query:
        q = title_query.lower()
        for win in list_windows(80):
            if q in win.title.lower() or q in win.process_name.lower():
                target = win.hwnd
                matched_title = win.title
                break
    if not target or not user32.IsWindow(target):
        return {"ok": False, "error": f"Window not found ({title_query or hwnd})"}

    act = action.lower().strip()
    if act == "focus":
        if user32.IsIconic(target):
            user32.ShowWindow(target, SW_RESTORE)
        ok = bool(user32.SetForegroundWindow(target))
        return {"ok": ok, "action": "focus", "hwnd": target, "title": matched_title}
    if act == "minimize":
        user32.ShowWindow(target, SW_SHOWMINIMIZED)
        return {"ok": True, "action": "minimize", "hwnd": target, "title": matched_title}
    if act == "maximize":
        user32.ShowWindow(target, SW_SHOWMAXIMIZED)
        return {"ok": True, "action": "maximize", "hwnd": target, "title": matched_title}
    if act == "restore":
        user32.ShowWindow(target, SW_RESTORE)
        return {"ok": True, "action": "restore", "hwnd": target, "title": matched_title}
    if act == "close":
        user32.PostMessageW(target, WM_CLOSE, 0, 0)
        return {"ok": True, "action": "close", "hwnd": target, "title": matched_title}
    return {"ok": False, "error": f"Unknown window action: {action}"}


def element_at_point(x: int, y: int) -> dict:
    """Inspect window & UI info at screen coordinates (x, y) using Win32."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    pt = wintypes.POINT(int(x), int(y))
    hwnd = user32.WindowFromPoint(pt)
    if not hwnd:
        return {"x": x, "y": y, "title": "", "class": "", "process": ""}
    root = user32.GetAncestor(hwnd, 2) or hwnd  # GA_ROOT = 2
    tlen = user32.GetWindowTextLengthW(root)
    tbuf = ctypes.create_unicode_buffer(max(1, tlen + 1))
    if tlen > 0:
        user32.GetWindowTextW(root, tbuf, tlen + 1)
    cbuf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cbuf, 256)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
    return {
        "x": x,
        "y": y,
        "hwnd": int(root),
        "title": tbuf.value,
        "class": cbuf.value,
        "process": _process_name(kernel32, int(pid.value)),
    }
