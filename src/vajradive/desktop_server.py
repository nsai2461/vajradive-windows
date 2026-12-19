"""VajraDive 2.0 Windows Desktop Engine — Local HTTP API Server.

Bridges the Electron Windows UI with native Win32 automation, screen capture,
Windows Credential Manager, Windows Speech API, UI Automation, and AI providers
(Claude, OpenAI, Gemini, Local AI / Ollama, and Demo mode).
"""

from __future__ import annotations

import base64
import hmac
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx

from ._win32 import ensure_dpi_aware
from .act.events import OSEvent
from .act.interrupt_win import run_hook, stop_hook
from .act.windows import VK_NAMES, WindowsBackend
from .capture.backends import MSSBackend
from .capture.displays_win import list_displays
from .win_credentials import delete_credential, get_credential, list_configured_providers, set_credential
from .win_desktop import is_consequential, launch_application, list_directory, open_browser_url, open_in_explorer
from .win_speech import listen_once, speak_text
from .win_uia import element_at_point, list_windows, manage_window

def _resolve_data_dir() -> Path:
    if env_dir := os.environ.get("VAJRADIVE_DATA_DIR"):
        return Path(env_dir)
    candidate = Path(os.environ.get("APPDATA", str(Path.home()))) / "VajraDive"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate
    except OSError:
        fallback = Path.cwd() / ".vajradive_data"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


APP_DATA_DIR = _resolve_data_dir()
SETTINGS_FILE = APP_DATA_DIR / "settings.json"
HISTORY_FILE = APP_DATA_DIR / "history.json"
API_TOKEN = os.environ.get("VAJRADIVE_API_TOKEN", "")

DEFAULT_SETTINGS = {
    "provider": "demo",
    "model": "demo:vajradive",
    "local_url": "http://localhost:11434/v1",
    "local_model": "llama3.2-vision",
    "global_shortcut": "CommandOrControl+Shift+Space",
    "require_approval": True,
    "tts_enabled": False,
    "capture_fps": 2,
    "capture_max_edge": 1280,
    "display_index": 0,
}

SYSTEM_PROMPT = """You are VajraDive 2.0, an intelligent Windows 10/11 desktop assistant.
You can see the user's current Windows screen (provided as an image) and help them understand their screen or automate Windows tasks.

When the user asks you to perform actions on their Windows PC, respond with BOTH a helpful concise explanation AND a JSON block of actions if actions are needed.
Format your response as JSON with this exact schema:
{
  "reply": "Your clear, helpful response to the user",
  "actions": [
    {"type": "launch_app", "target": "notepad", "description": "Open Notepad"},
    {"type": "open_url", "url": "https://example.com", "description": "Open URL in browser"},
    {"type": "click", "x": 500, "y": 300, "button": "left", "description": "Click at (500, 300)"},
    {"type": "double_click", "x": 500, "y": 300, "description": "Double-click at (500, 300)"},
    {"type": "move", "x": 500, "y": 300, "description": "Move mouse to (500, 300)"},
    {"type": "type", "text": "Hello Windows", "description": "Type text"},
    {"type": "press", "key": "enter", "description": "Press Enter"},
    {"type": "hotkey", "keys": ["ctrl", "c"], "description": "Copy selection"},
    {"type": "window", "title": "Notepad", "action": "focus", "description": "Focus Notepad window"},
    {"type": "navigate_folder", "path": "C:\\\\Users", "description": "Open folder in Explorer"}
  ]
}
If no desktop actions are needed (e.g. answering a question about the screen), return `"actions": []`.
Always return valid JSON only."""


class EngineState:
    def __init__(self) -> None:
        ensure_dpi_aware()
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.emergency_stopped = False
        self.activity: list[dict[str, Any]] = []
        self.capturer = MSSBackend()
        self.input_backend = WindowsBackend()
        self.last_esc_time = 0.0
        self._monitor: WinInputMonitor | None = None
        self._start_emergency_monitor()

    def _start_emergency_monitor(self) -> None:
        state = self

        class _Monitor:
            def __init__(self) -> None:
                self.error: str | None = None
                self._ready = threading.Event()
                self._hook_thread_id: int | None = None
                self._thread: threading.Thread | None = None

            def handle(self, kind: str, keycode: int | None, tagged: bool) -> None:
                if tagged:
                    return
                if kind == "key_down" and keycode == 0x1B:  # VK_ESCAPE
                    now = time.monotonic()
                    if now - state.last_esc_time < 0.6:
                        state.trigger_emergency_stop("Double-Esc pressed")
                    state.last_esc_time = now

            def start(self) -> None:
                self._thread = threading.Thread(target=run_hook, args=(self,), daemon=True)
                self._thread.start()
                self._ready.wait(timeout=2.0)

        try:
            self._monitor = _Monitor()
            self._monitor.start()
        except Exception:
            self._monitor = None

    def log_activity(self, kind: str, message: str, status: str = "info") -> None:
        with self.lock:
            self.activity.append(
                {
                    "id": f"{int(time.time() * 1000)}-{len(self.activity)}",
                    "timestamp": time.strftime("%H:%M:%S"),
                    "kind": kind,
                    "message": message,
                    "status": status,
                }
            )
            if len(self.activity) > 100:
                self.activity = self.activity[-100:]

    def trigger_emergency_stop(self, reason: str = "User triggered Emergency Stop") -> None:
        self.emergency_stopped = True
        try:
            self.input_backend.release_all()
        except Exception:
            pass
        self.log_activity("emergency_stop", f"EMERGENCY STOP: {reason}", "error")

    def resume(self) -> None:
        self.emergency_stopped = False
        self.log_activity("system", "Automation resumed", "ok")


STATE = EngineState()


def load_settings() -> dict[str, Any]:
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            merged = dict(DEFAULT_SETTINGS)
            merged.update(data)
            return merged
        except Exception:
            pass
    return dict(DEFAULT_SETTINGS)


def save_settings(updates: dict[str, Any]) -> dict[str, Any]:
    current = load_settings()
    current.update(updates)
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return current


def load_history() -> list[dict[str, Any]]:
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def append_history(entry: dict[str, Any]) -> None:
    items = load_history()
    items.append(entry)
    items = items[-200:]
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def capture_screenshot_b64(display_index: int = 0, max_edge: int = 1280) -> dict[str, Any]:
    displays = list_displays()
    if not displays:
        raise RuntimeError("No displays detected")
    idx = max(0, min(display_index, len(displays) - 1))
    disp = displays[idx]
    img = STATE.capturer.grab(disp, max_edge=max_edge)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=78)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return {
        "ok": True,
        "image_b64": b64,
        "width": img.width,
        "height": img.height,
        "display_width": disp.width_pt,
        "display_height": disp.height_pt,
        "displays": [
            {"index": i, "id": d.display_id, "width": d.width_pt, "height": d.height_pt, "main": d.is_main}
            for i, d in enumerate(displays)
        ],
    }


def _parse_ai_json(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if "```json" in text:
        text = text.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in text:
        text = text.split("```", 1)[1].split("```", 1)[0].strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "reply" in parsed:
            actions = parsed.get("actions") or []
            for act in actions:
                act["requires_approval"] = is_consequential(str(act.get("type", "")))
            return {"reply": str(parsed["reply"]), "actions": actions}
    except Exception:
        pass
    return {"reply": raw_text.strip(), "actions": []}


def _demo_response(prompt: str, shot: dict[str, Any]) -> dict[str, Any]:
    low = prompt.lower()
    actions: list[dict[str, Any]] = []
    if "notepad" in low:
        actions.append({"type": "launch_app", "target": "notepad", "description": "Launch Windows Notepad"})
        reply = "I can open Notepad for you. Please approve the action below to launch it."
    elif "calculator" in low or "calc" in low:
        actions.append({"type": "launch_app", "target": "calculator", "description": "Launch Windows Calculator"})
        reply = "I can open Calculator for you. Approve below to proceed."
    elif "browser" in low or "google" in low or "search" in low:
        actions.append({"type": "open_url", "url": "https://www.google.com", "description": "Open Google in default browser"})
        reply = "I can open your default Windows browser. Please approve the action."
    elif "screen" in low or "see" in low or "analyze" in low:
        reply = (
            f"Screen Understanding (Demo Mode): Captured your primary Windows display at "
            f"{shot['display_width']}x{shot['display_height']} (preview {shot['width']}x{shot['height']}). "
            f"Configure Claude, OpenAI, Gemini, or Local AI in Settings for full vision reasoning."
        )
    else:
        reply = (
            f"VajraDive Demo Mode received: '{prompt}'. Screen capture is active "
            f"({shot['display_width']}x{shot['display_height']}). Try asking to open Notepad, "
            f"analyze the screen, or connect an AI provider in Settings."
        )
    for act in actions:
        act["requires_approval"] = is_consequential(str(act.get("type", "")))
    return {"reply": reply, "actions": actions}


def _post_with_retry(url: str, *, headers: dict[str, str], json_body: dict[str, Any], timeout: float) -> httpx.Response:
    """POST to an AI provider with HTTP 429 rate-limit backoff."""
    delay = 1.0
    for attempt in range(3):
        resp = httpx.post(url, headers=headers, json=json_body, timeout=timeout)
        if resp.status_code == 429 and attempt < 2:
            retry_after = resp.headers.get("Retry-After")
            wait_s = float(retry_after) if (retry_after and retry_after.isdigit()) else delay
            time.sleep(min(wait_s, 10.0))
            delay *= 2
            continue
        if resp.status_code == 401:
            raise RuntimeError("Authentication failed (401). Please check your API key in Settings.")
        if resp.status_code == 429:
            raise RuntimeError("Rate limit exceeded (429). Please wait a moment and try again.")
        resp.raise_for_status()
        return resp
    raise RuntimeError("Provider request failed after retries")


def call_ai_provider(prompt: str, provider: str, model: str, shot: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    p = provider.lower().strip()
    if p == "demo":
        return _demo_response(prompt, shot)

    img_b64 = shot["image_b64"]
    user_context = f"Screen resolution: {shot['display_width']}x{shot['display_height']}.\nUser request: {prompt}"

    if p == "anthropic":
        api_key = get_credential("anthropic") or os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("Anthropic API key not found. Add it in Settings -> Windows Credential Manager.")
        model_id = model.split(":", 1)[-1] or "claude-sonnet-4-20250514"
        resp = _post_with_retry(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json_body={
                "model": model_id,
                "max_tokens": 1024,
                "system": SYSTEM_PROMPT,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img_b64}},
                            {"type": "text", "text": user_context},
                        ],
                    }
                ],
            },
            timeout=60.0,
        )
        data = resp.json()
        text = "".join(blk.get("text", "") for blk in data.get("content", []) if blk.get("type") == "text")
        return _parse_ai_json(text)

    if p == "gemini":
        api_key = get_credential("gemini") or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("Gemini API key not found. Add it in Settings -> Windows Credential Manager.")
        model_id = model.split(":", 1)[-1] or "gemini-2.5-flash"
        resp = _post_with_retry(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={api_key}",
            headers={"Content-Type": "application/json"},
            json_body={
                "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [
                    {
                        "parts": [
                            {"inlineData": {"mimeType": "image/jpeg", "data": img_b64}},
                            {"text": user_context},
                        ]
                    }
                ],
            },
            timeout=60.0,
        )
        data = resp.json()
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text = "".join(pt.get("text", "") for pt in parts)
        return _parse_ai_json(text)

    if p in ("openai", "local"):
        if p == "openai":
            api_key = get_credential("openai") or os.environ.get("OPENAI_API_KEY")
            if not api_key:
                raise RuntimeError("OpenAI API key not found. Add it in Settings -> Windows Credential Manager.")
            base_url = "https://api.openai.com/v1"
            model_id = model.split(":", 1)[-1] or "gpt-4o"
        else:
            api_key = get_credential("local") or "ollama"
            base_url = str(settings.get("local_url") or "http://localhost:11434/v1").rstrip("/")
            model_id = str(settings.get("local_model") or "llama3.2-vision")

        resp = _post_with_retry(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json_body={
                "model": model_id,
                "max_tokens": 1024,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_context},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                        ],
                    },
                ],
            },
            timeout=90.0,
        )
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        return _parse_ai_json(text)

    raise RuntimeError(f"Unsupported provider: {provider}")


def execute_action(act: dict[str, Any]) -> dict[str, Any]:
    if STATE.emergency_stopped:
        return {"ok": False, "error": "Blocked: Emergency Stop is active"}
    kind = str(act.get("type", "")).lower().strip()
    if kind == "move":
        x, y = float(act["x"]), float(act["y"])
        STATE.input_backend.post(OSEvent(kind="mouse_move", x=x, y=y))
        STATE.log_activity("mouse", f"Moved mouse to ({int(x)}, {int(y)})", "ok")
        return {"ok": True, "action": "move", "x": x, "y": y}
    if kind in ("click", "double_click", "right_click"):
        x, y = float(act["x"]), float(act["y"])
        btn = "right" if kind == "right_click" else str(act.get("button", "left"))
        clicks = 2 if kind == "double_click" else int(act.get("clicks", 1))
        STATE.input_backend.post(OSEvent(kind="mouse_move", x=x, y=y))
        for _ in range(clicks):
            if STATE.emergency_stopped:
                return {"ok": False, "error": "Aborted by Emergency Stop"}
            STATE.input_backend.post(OSEvent(kind="mouse_down", x=x, y=y, button=btn))
            time.sleep(0.03)
            STATE.input_backend.post(OSEvent(kind="mouse_up", x=x, y=y, button=btn))
            time.sleep(0.04)
        STATE.log_activity("mouse", f"{kind} at ({int(x)}, {int(y)})", "ok")
        return {"ok": True, "action": kind, "x": x, "y": y}
    if kind == "type":
        text = str(act.get("text", ""))
        STATE.input_backend.post(OSEvent(kind="unicode", text=text))
        STATE.log_activity("keyboard", f"Typed {len(text)} chars", "ok")
        return {"ok": True, "action": "type", "length": len(text)}
    if kind == "press":
        key = str(act.get("key", "")).lower().strip()
        if key == "enter":
            key = "return"
        if key not in VK_NAMES:
            return {"ok": False, "error": f"Unknown key: {key}"}
        STATE.input_backend.post(OSEvent(kind="key_down", key=key))
        time.sleep(0.02)
        STATE.input_backend.post(OSEvent(kind="key_up", key=key))
        STATE.log_activity("keyboard", f"Pressed {key}", "ok")
        return {"ok": True, "action": "press", "key": key}
    if kind == "hotkey":
        keys = [str(k).lower().strip() for k in act.get("keys", [])]
        keys = ["return" if k == "enter" else k for k in keys]
        if not keys or any(k not in VK_NAMES for k in keys):
            return {"ok": False, "error": f"Invalid hotkey: {keys}"}
        for k in keys:
            STATE.input_backend.post(OSEvent(kind="key_down", key=k))
        time.sleep(0.03)
        for k in reversed(keys):
            STATE.input_backend.post(OSEvent(kind="key_up", key=k))
        STATE.log_activity("keyboard", f"Hotkey {'+'.join(keys)}", "ok")
        return {"ok": True, "action": "hotkey", "keys": keys}
    if kind == "launch_app":
        res = launch_application(str(act.get("target", "")))
        STATE.log_activity("app", f"Launch {act.get('target')}", "ok" if res.get("ok") else "error")
        return res
    if kind == "open_url":
        res = open_browser_url(str(act.get("url", "")))
        STATE.log_activity("browser", f"Open {res.get('url', act.get('url'))}", "ok" if res.get("ok") else "error")
        return res
    if kind == "window":
        res = manage_window(
            hwnd=act.get("hwnd"),
            title_query=act.get("title"),
            action=str(act.get("action", "focus")),
        )
        STATE.log_activity("window", f"Window {act.get('action', 'focus')}: {act.get('title') or act.get('hwnd')}", "ok" if res.get("ok") else "error")
        return res
    if kind == "navigate_folder":
        res = open_in_explorer(str(act.get("path", "")))
        STATE.log_activity("files", f"Open folder {act.get('path')}", "ok" if res.get("ok") else "error")
        return res
    return {"ok": False, "error": f"Unknown action type: {kind}"}


class VajraHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep stdout clean

    def _send_json(self, code: int, payload: Any) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        origin = self.headers.get("Origin", "")
        if origin == "null":
            self.send_header("Access-Control-Allow-Origin", "null")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(raw)

    def _is_authorized(self) -> bool:
        if not API_TOKEN:
            return True
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        token = auth[7:].strip()
        return hmac.compare_digest(token, API_TOKEN)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > 1_048_576:
            raise ValueError("Request payload too large")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self._send_json(204, {})

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        if path != "/api/health" and not self._is_authorized():
            self._send_json(401, {"ok": False, "error": "Unauthorized"})
            return
        try:
            if path == "/api/health":
                self._send_json(200, {"ok": True, "app": "VajraDive", "version": "2.0.0", "platform": "windows"})
            elif path == "/api/status":
                settings = load_settings()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "emergency_stopped": STATE.emergency_stopped,
                        "credentials": list_configured_providers(),
                        "settings": settings,
                        "activity": STATE.activity[-30:],
                    },
                )
            elif path == "/api/screenshot":
                settings = load_settings()
                idx = int(qs.get("display", [settings.get("display_index", 0)])[0])
                edge = int(qs.get("max_edge", [settings.get("capture_max_edge", 1280)])[0])
                self._send_json(200, capture_screenshot_b64(idx, edge))
            elif path == "/api/windows":
                wins = [w.to_dict() for w in list_windows(50)]
                self._send_json(200, {"ok": True, "windows": wins})
            elif path == "/api/element":
                x = int(qs.get("x", [0])[0])
                y = int(qs.get("y", [0])[0])
                self._send_json(200, {"ok": True, "element": element_at_point(x, y)})
            elif path == "/api/files":
                p = qs.get("path", [None])[0]
                self._send_json(200, list_directory(p))
            elif path == "/api/credentials":
                self._send_json(200, {"ok": True, "providers": list_configured_providers()})
            elif path == "/api/settings":
                self._send_json(200, {"ok": True, "settings": load_settings()})
            elif path == "/api/history":
                self._send_json(200, {"ok": True, "history": load_history()})
            else:
                self._send_json(404, {"ok": False, "error": "Not found"})
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if not self._is_authorized():
            self._send_json(401, {"ok": False, "error": "Unauthorized"})
            return
        try:
            body = self._read_json()
            if path == "/api/chat":
                prompt = str(body.get("prompt", "")).strip()
                if not prompt:
                    self._send_json(400, {"ok": False, "error": "Empty prompt"})
                    return
                settings = load_settings()
                provider = str(body.get("provider") or settings.get("provider") or "demo")
                model = str(body.get("model") or settings.get("model") or "demo:vajradive")
                shot = capture_screenshot_b64(
                    int(settings.get("display_index", 0)),
                    int(settings.get("capture_max_edge", 1280)),
                )
                STATE.log_activity("ai", f"Thinking with {provider}:{model}...", "info")
                result = call_ai_provider(prompt, provider, model, shot, settings)
                STATE.log_activity("ai", f"Responded ({len(result.get('actions', []))} proposed actions)", "ok")
                append_history(
                    {
                        "id": int(time.time() * 1000),
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "provider": provider,
                        "model": model,
                        "prompt": prompt,
                        "reply": result["reply"],
                        "actions": result.get("actions", []),
                    }
                )
                if settings.get("tts_enabled") and result.get("reply"):
                    speak_text(result["reply"])
                self._send_json(200, {"ok": True, **result, "screenshot": shot["image_b64"]})
            elif path == "/api/execute":
                actions = body.get("actions")
                if actions is None and "type" in body:
                    actions = [body]
                settings = load_settings()
                if settings.get("require_approval", True) and not body.get("approved", False):
                    if any(is_consequential(str(a.get("type", ""))) for a in (actions or [])):
                        self._send_json(403, {"ok": False, "error": "Approval required for consequential actions"})
                        return
                results = [execute_action(a) for a in (actions or [])]
                self._send_json(200, {"ok": all(r.get("ok") for r in results), "results": results})
            elif path == "/api/emergency-stop":
                STATE.trigger_emergency_stop(str(body.get("reason", "UI Emergency Stop")))
                self._send_json(200, {"ok": True, "emergency_stopped": True})
            elif path == "/api/resume":
                STATE.resume()
                self._send_json(200, {"ok": True, "emergency_stopped": False})
            elif path == "/api/credentials":
                provider = str(body.get("provider", "")).strip().lower()
                secret = str(body.get("secret", "")).strip()
                ok = set_credential(provider, secret)
                STATE.log_activity("security", f"Updated credential for {provider} in Windows Credential Manager", "ok")
                self._send_json(200, {"ok": ok, "providers": list_configured_providers()})
            elif path == "/api/settings":
                updated = save_settings(body)
                self._send_json(200, {"ok": True, "settings": updated})
            elif path == "/api/voice/listen":
                res = listen_once(int(body.get("timeout", 6)))
                self._send_json(200, res)
            elif path == "/api/voice/speak":
                res = speak_text(str(body.get("text", "")), int(body.get("rate", 1)))
                self._send_json(200, res)
            elif path == "/api/history/clear":
                if HISTORY_FILE.exists():
                    HISTORY_FILE.unlink()
                self._send_json(200, {"ok": True})
            else:
                self._send_json(404, {"ok": False, "error": "Not found"})
        except Exception as exc:
            STATE.log_activity("error", str(exc), "error")
            self._send_json(500, {"ok": False, "error": str(exc)})

    def do_DELETE(self) -> None:
        if not self._is_authorized():
            self._send_json(401, {"ok": False, "error": "Unauthorized"})
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/credentials":
            qs = urllib.parse.parse_qs(parsed.query)
            provider = qs.get("provider", [""])[0]
            ok = delete_credential(provider)
            self._send_json(200, {"ok": ok, "providers": list_configured_providers()})
        else:
            self._send_json(404, {"ok": False, "error": "Not found"})


def main(host: str = "127.0.0.1", port: int = 19840) -> None:
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    server = ThreadingHTTPServer((host, port), VajraHandler)
    print(f"VajraDive Engine listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
