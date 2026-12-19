"""Windows application launching, browser interaction, and file/folder navigation."""

from __future__ import annotations

import os
import subprocess
import webbrowser
from pathlib import Path

APP_ALIASES = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "cmd": "cmd.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "powershell": "powershell.exe",
    "edge": "msedge.exe",
    "chrome": "chrome.exe",
    "vscode": "code",
    "vs code": "code",
    "settings": "ms-settings:",
    "task manager": "taskmgr.exe",
}

CONSEQUENTIAL_ACTIONS = {
    "click",
    "double_click",
    "right_click",
    "type",
    "hotkey",
    "press",
    "launch_app",
    "open_url",
    "close_window",
    "navigate_folder",
}


def is_consequential(action_type: str) -> bool:
    return action_type.lower().strip() in CONSEQUENTIAL_ACTIONS


def launch_application(target: str) -> dict:
    """Launch a Windows application by alias, executable name, or path."""
    raw = (target or "").strip()
    if not raw:
        return {"ok": False, "error": "Empty application target"}
    resolved = APP_ALIASES.get(raw.lower(), raw)
    try:
        if resolved.startswith("ms-"):
            os.startfile(resolved)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(
                resolved,
                shell=True,
                creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
            )
        return {"ok": True, "launched": resolved}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def open_browser_url(url: str) -> dict:
    """Open a URL or web search in the default Windows browser."""
    raw = (url or "").strip()
    if not raw:
        return {"ok": False, "error": "Empty URL"}
    if not (raw.startswith("http://") or raw.startswith("https://")):
        if "." in raw and " " not in raw:
            raw = "https://" + raw
        else:
            from urllib.parse import quote_plus

            raw = f"https://www.google.com/search?q={quote_plus(raw)}"
    ok = webbrowser.open(raw)
    return {"ok": ok, "url": raw}


def list_directory(path_str: str | None = None, limit: int = 50) -> dict:
    """List files and folders at a Windows path (defaults to user home)."""
    target = Path(path_str).expanduser() if path_str else Path.home()
    if not target.exists():
        return {"ok": False, "error": f"Path does not exist: {target}"}
    if target.is_file():
        return {
            "ok": True,
            "path": str(target),
            "is_file": True,
            "size": target.stat().st_size,
        }
    items = []
    try:
        for entry in sorted(os.scandir(target), key=lambda e: (not e.is_dir(), e.name.lower())):
            if len(items) >= limit:
                break
            items.append(
                {
                    "name": entry.name,
                    "path": entry.path,
                    "is_dir": entry.is_dir(),
                }
            )
        return {"ok": True, "path": str(target), "is_file": False, "items": items}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def open_in_explorer(path_str: str | None = None) -> dict:
    """Open a folder or file in Windows File Explorer."""
    target = str(Path(path_str).expanduser()) if path_str else str(Path.home())
    if not os.path.exists(target):
        return {"ok": False, "error": f"Path not found: {target}"}
    try:
        os.startfile(target)  # type: ignore[attr-defined]
        return {"ok": True, "opened": target}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
