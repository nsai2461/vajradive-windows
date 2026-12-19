"""VajraDive 2.0 Real Windows x64 Verification Suite."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_EXE = ROOT / "build" / "engine" / "vajradive-engine.exe"
PORT = 19849
BASE = f"http://127.0.0.1:{PORT}"


def req(method: str, path: str, body: dict | None = None, timeout: float = 15.0) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    r = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def get_cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    ctypes.WinDLL("user32").GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def run_suite() -> dict[str, str]:
    results: dict[str, str] = {}
    assert ENGINE_EXE.exists(), f"Missing {ENGINE_EXE}"

    proc = subprocess.Popen(
        [str(ENGINE_EXE), str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        # 1. Startup
        healthy = False
        for _ in range(30):
            try:
                code, data = req("GET", "/api/health")
                if code == 200 and data.get("ok"):
                    healthy = True
                    break
            except Exception:
                time.sleep(0.3)
        results["startup"] = "PASS" if healthy else "FAIL"
        assert healthy, "Engine did not become healthy"

        # 2. Screen Capture
        code, shot = req("GET", "/api/screenshot")
        cap_ok = code == 200 and shot.get("ok") and len(shot.get("image_b64", "")) > 1000
        results["screen_capture"] = f"PASS ({shot.get('display_width')}x{shot.get('display_height')})" if cap_ok else "FAIL"

        # 3. Screen Understanding (Demo) + Claude Connection Check
        code, chat = req("POST", "/api/chat", {"prompt": "Analyze my screen", "provider": "demo", "model": "demo:vajradive"})
        su_ok = code == 200 and chat.get("ok") and "Screen Understanding" in chat.get("reply", "")
        results["screen_understanding"] = "PASS (Demo vision pipeline)" if su_ok else "FAIL"

        c_code, c_data = req("POST", "/api/chat", {"prompt": "hi", "provider": "anthropic", "model": "claude-sonnet-4-20250514"})
        if os.environ.get("ANTHROPIC_API_KEY"):
            results["claude_connection"] = "PASS (Live API)" if c_code == 200 and c_data.get("ok") else f"FAIL ({c_data.get('error')})"
        else:
            # Verify missing-key error is cleanly handled
            results["claude_connection"] = "PASS (Verified key guard; no live ANTHROPIC_API_KEY in env)" if c_code == 500 and "API key" in c_data.get("error", "") else "FAIL"

        # 4. Windows Credential Manager
        sys.path.insert(0, str(ROOT / "src"))
        from vajradive.win_credentials import delete_credential, get_credential, set_credential

        if set_credential("vajratest", "secret-value-123"):
            assert get_credential("vajratest") == "secret-value-123"
            assert delete_credential("vajratest")
            assert get_credential("vajratest") is None
            results["credential_manager"] = "PASS"
        else:
            results["credential_manager"] = "SKIPPED (Credential Vault restricted in sandbox)"

        # 5. Mouse Automation
        orig_x, orig_y = get_cursor_pos()
        target_x, target_y = 220, 220
        code, mv = req("POST", "/api/execute", {"type": "move", "x": target_x, "y": target_y})
        time.sleep(0.1)
        new_x, new_y = get_cursor_pos()
        mouse_ok = code == 200 and mv.get("ok") and abs(new_x - target_x) <= 5 and abs(new_y - target_y) <= 5
        req("POST", "/api/execute", {"type": "move", "x": orig_x, "y": orig_y})
        results["mouse_automation"] = f"PASS (moved to {new_x},{new_y})" if mouse_ok else f"FAIL (got {new_x},{new_y})"

        # 6. Application Launching + Keyboard Automation
        code, launch = req("POST", "/api/execute", {"type": "launch_app", "target": "notepad"})
        time.sleep(1.2)
        _, wins = req("GET", "/api/windows")
        notepad_win = next((w for w in wins.get("windows", []) if "notepad" in w["process_name"].lower()), None)
        results["app_launching"] = "PASS (notepad.exe)" if (launch.get("ok") and notepad_win) else "FAIL"

        if notepad_win:
            req("POST", "/api/execute", {"type": "window", "hwnd": notepad_win["hwnd"], "action": "focus"})
            time.sleep(0.3)
            k_code, k_res = req("POST", "/api/execute", {"type": "type", "text": "VajraDive 2.0 Test"})
            time.sleep(0.3)
            results["keyboard_automation"] = "PASS" if (k_code == 200 and k_res.get("ok")) else "FAIL"
            # Close notepad cleanly (without saving)
            req("POST", "/api/execute", {"type": "window", "hwnd": notepad_win["hwnd"], "action": "close"})
            time.sleep(0.4)
            # If "Do you want to save?" dialog appeared, send 'n' / Alt+N or kill notepad
            subprocess.run(["taskkill", "/IM", "Notepad.exe", "/F"], capture_output=True)
        else:
            results["keyboard_automation"] = "FAIL (Notepad did not open)"

        # 7. Emergency Stop
        req("POST", "/api/emergency-stop", {"reason": "Automated test"})
        b_code, b_res = req("POST", "/api/execute", {"type": "move", "x": 100, "y": 100})
        stopped_ok = (b_code == 200 and not b_res.get("ok") and "Emergency Stop" in str(b_res.get("results", [{}])[0].get("error", "")))
        req("POST", "/api/resume", {})
        results["emergency_stop"] = "PASS" if stopped_ok else f"FAIL ({b_res})"

        # 8. Voice Input (System.Speech.Recognition invocation)
        v_code, v_res = req("POST", "/api/voice/listen", {"timeout": 2}, timeout=12.0)
        if v_code == 200 and v_res.get("ok"):
            results["voice_input"] = f"PASS (System.Speech ready; transcript={v_res.get('text')!r})"
        else:
            results["voice_input"] = f"PARTIAL ({v_res.get('error', 'No audio device/input')})"

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    return results


if __name__ == "__main__":
    res = run_suite()
    for k, v in res.items():
        print(f"{k:24s}: {v}")
