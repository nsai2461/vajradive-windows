"""VajraDive 2.0 Security, AI Provider Guard, and Safety Verification."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_EXE = ROOT / "build" / "engine" / "vajradive-engine.exe"
PORT = 19858
TOKEN = "test-release-token-9bc046da"
BASE = f"http://127.0.0.1:{PORT}"


def http_call(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), json.loads(exc.read().decode("utf-8"))


def main() -> None:
    env = dict(os.environ, VAJRADIVE_API_TOKEN=TOKEN)
    proc = subprocess.Popen([str(ENGINE_EXE), str(PORT)], cwd=str(ROOT), env=env)
    try:
        for _ in range(30):
            try:
                c, _, d = http_call("GET", "/api/health")
                if c == 200 and d.get("ok"):
                    break
            except Exception:
                time.sleep(0.3)

        # 1. Unauthenticated access must be rejected (401)
        c, _, _ = http_call("GET", "/api/status")
        assert c == 401, f"Expected 401 for unauthenticated /api/status, got {c}"
        c, _, _ = http_call("POST", "/api/execute", {"type": "move", "x": 100, "y": 100})
        assert c == 401, f"Expected 401 for unauthenticated /api/execute, got {c}"
        print("1. Bearer token auth enforcement: PASS")

        # 2. CORS wildcard must NOT be present for external origins
        auth_hdr = {"Authorization": f"Bearer {TOKEN}", "Origin": "https://evil.example"}
        c, hdrs, _ = http_call("GET", "/api/status", headers=auth_hdr)
        assert c == 200
        assert hdrs.get("Access-Control-Allow-Origin") != "*", "Wildcard CORS must not be set"
        print("2. Origin / CORS restriction: PASS")

        # 3. Approval gate must block unapproved consequential actions (403)
        c, _, d = http_call(
            "POST",
            "/api/execute",
            {"type": "launch_app", "target": "notepad"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert c == 403 and "Approval required" in d.get("error", ""), f"Expected 403 approval gate, got {c} {d}"
        print("3. Consequential action approval gate: PASS")

        # 4. Provider missing-key / local endpoint error handling
        for prov, model in [
            ("anthropic", "claude-sonnet-4-20250514"),
            ("openai", "gpt-4o"),
            ("gemini", "gemini-2.5-flash"),
            ("local", "llama3.2-vision"),
        ]:
            c, _, d = http_call(
                "POST",
                "/api/chat",
                {"prompt": "hello", "provider": prov, "model": model},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            print(f"4. Provider {prov:10s} check: HTTP {c} -> {d.get('error', d.get('reply', ''))[:70]}")

        # 5. Emergency Stop blocks even approved execution
        http_call("POST", "/api/emergency-stop", {"reason": "Security test"}, headers={"Authorization": f"Bearer {TOKEN}"})
        c, _, d = http_call(
            "POST",
            "/api/execute",
            {"type": "move", "x": 100, "y": 100, "approved": True},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert not d.get("ok"), "Emergency stop must block approved execution"
        http_call("POST", "/api/resume", {}, headers={"Authorization": f"Bearer {TOKEN}"})
        print("5. Emergency stop override: PASS")

    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
