"""Bring the target window back to the front on Windows before keyboard input."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import time
from typing import Protocol


REFOCUS_TIMEOUT_S = 1.0
REFOCUS_POLL_S = 0.05
SW_RESTORE = 9


class FrontApp(Protocol):
    def front_pid(self) -> int | None: ...
    def activate(self, pid: int) -> bool: ...
    def open_app(self, pid: int) -> bool: ...
    def bundle_id(self, pid: int) -> str | None: ...
    def app_name(self, pid: int) -> str | None: ...


class WindowsFrontApp:
    """Win32 foreground window reader and activator."""

    def __init__(self) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    def _find_window_for_pid(self, pid: int) -> int | None:
        found: list[int] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lparam):
            if not self._user32.IsWindowVisible(hwnd):
                return True
            win_pid = wintypes.DWORD()
            self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
            if int(win_pid.value) == pid:
                found.append(int(hwnd))
                return False
            return True

        self._user32.EnumWindows(WNDENUMPROC(cb), 0)
        return found[0] if found else None

    def front_pid(self) -> int | None:
        hwnd = self._user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) if pid.value else None

    def activate(self, pid: int) -> bool:
        hwnd = self._find_window_for_pid(pid)
        if not hwnd:
            return False
        if self._user32.IsIconic(hwnd):
            self._user32.ShowWindow(hwnd, SW_RESTORE)
        return bool(self._user32.SetForegroundWindow(hwnd))

    def open_app(self, pid: int) -> bool:
        return self.activate(pid)

    def bundle_id(self, pid: int) -> str | None:
        return self.app_name(pid)

    def app_name(self, pid: int) -> str | None:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = self._kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(len(buf))
            if self._kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return buf.value.rsplit("\\", 1)[-1]
            return None
        finally:
            self._kernel32.CloseHandle(handle)


def make_front_app() -> FrontApp:
    return WindowsFrontApp()


def bring_to_front(
    front: FrontApp,
    target_pid: int,
    *,
    timeout: float = REFOCUS_TIMEOUT_S,
    poll: float = REFOCUS_POLL_S,
) -> bool:
    """Activate `target_pid` and verify it becomes the foreground window."""
    if front.front_pid() == target_pid:
        return True
    front.activate(target_pid)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if front.front_pid() == target_pid:
            return True
        time.sleep(poll)
    return front.front_pid() == target_pid
