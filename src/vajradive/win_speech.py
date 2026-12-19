"""Windows Speech API integration: SAPI TTS + System.Speech Recognition."""

from __future__ import annotations

import subprocess
import threading


_tts_lock = threading.Lock()


def speak_text(text: str, rate: int = 1) -> dict:
    """Speak text aloud using Windows SAPI.SpVoice."""
    cleaned = (text or "").strip()
    if not cleaned:
        return {"ok": False, "error": "Empty text"}

    def _run():
        with _tts_lock:
            try:
                import win32com.client

                voice = win32com.client.Dispatch("SAPI.SpVoice")
                voice.Rate = max(-10, min(10, int(rate)))
                voice.Speak(cleaned[:1000])
            except Exception:
                # Fallback to PowerShell System.Speech
                safe = cleaned[:500].replace("'", "''")
                subprocess.run(
                    [
                        "powershell",
                        "-NoProfile",
                        "-Command",
                        f"Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak('{safe}')",
                    ],
                    capture_output=True,
                    timeout=15,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True, "spoken": cleaned[:120]}


def listen_once(timeout_seconds: int = 6) -> dict:
    """Capture a single spoken phrase using Windows System.Speech.Recognition."""
    timeout = max(2, min(15, int(timeout_seconds)))
    ps_script = f"""
Add-Type -AssemblyName System.Speech
try {{
    $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
    $rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $rec.SetInputToDefaultAudioDevice()
    $res = $rec.Recognize([TimeSpan]::FromSeconds({timeout}))
    if ($res -ne $null -and $res.Text) {{
        Write-Output $res.Text
    }}
}} catch {{
    Write-Error $_.Exception.Message
    exit 1
}}
"""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=timeout + 5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            err = (proc.stderr or "Windows Speech Recognition unavailable").strip()
            return {"ok": False, "text": "", "error": err}
        transcript = (proc.stdout or "").strip()
        return {"ok": True, "text": transcript}
    except subprocess.TimeoutExpired:
        return {"ok": False, "text": "", "error": "Voice listen timed out"}
    except Exception as exc:
        return {"ok": False, "text": "", "error": str(exc)}
