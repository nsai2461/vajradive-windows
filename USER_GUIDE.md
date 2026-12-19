# VajraDive 2.0 — User Guide

## 1. AI Provider & API Key Setup
VajraDive supports five modes via the **Model Selector** in the top titlebar:
- **Demo Mode (Offline):** Built-in offline responses for testing screen capture and desktop actions without an API key.
- **Anthropic Claude:** `claude-sonnet-4-20250514`, `claude-3-5-haiku-20241022`
- **OpenAI:** `gpt-4o`, `gpt-4o-mini`
- **Google Gemini:** `gemini-2.5-flash`, `gemini-2.5-pro`
- **Local AI (Ollama / LM Studio):** Any OpenAI-compatible vision endpoint (default `http://localhost:11434/v1`, model `llama3.2-vision`).

### Storing API Keys
1. Open **Settings** in the left navigation rail.
2. Paste your API key for Anthropic, OpenAI, or Google Gemini and click **Save**.
3. Keys are stored securely in **Windows Credential Manager** under `VajraDive/<provider>` — never in plaintext config files.

---

## 2. Voice Setup & Usage
VajraDive uses Windows' built-in **System.Speech.Recognition** (microphone input) and **SAPI.SpVoice** (text-to-speech).
1. Ensure Windows Microphone access is enabled: **Windows Settings → Privacy & security → Microphone → Let desktop apps access your microphone**.
2. Click the **Microphone button** in the chat bar, click the **Voice Ready** orb in the sidebar, or press **`Ctrl+Shift+Space`** globally.
3. Speak your command clearly (6-second listening window).
4. Optional: Enable **Speak AI Responses (Windows SAPI TTS)** in **Settings**.

---

## 3. Computer Control & Safety
- **Live Screen Preview:** Captures your primary Windows display (`mss`, DPI-aware) and sends a scaled JPEG to the selected vision model only when you submit a prompt or click **Capture**. There is **no hidden background recording** when idle.
- **Approval Gate:** All consequential actions (`click`, `double_click`, `right_click`, `type`, `hotkey`, `press`, `launch_app`, `open_url`, `window`, `navigate_folder`) display an **Approval Required** card in chat. Actions only execute after you click **Approve & Execute**.
- **Emergency Stop:**
  - Press **`Esc` twice** rapidly anywhere in Windows,
  - Press **`Ctrl+Shift+Esc`**,
  - Click **EMERGENCY STOP** in the top bar, or
  - Right-click the **System Tray** icon → **Emergency Stop**.
  When active, all automation is blocked until you click **RESUME AUTOMATION**.

---

## 4. Known Limitations (`v2.0.0-preview`)
- Binaries are **not digitally signed** (Windows SmartScreen warning on first launch).
- Voice input uses Windows `System.Speech` dictation grammar with a 6-second capture window rather than continuous streaming wake-word detection.
- `SendInput` cannot inject input into elevated (Administrator/UAC) windows due to Windows UIPI security boundaries unless VajraDive itself is run elevated.
- Cloud AI providers (Claude, OpenAI, Gemini) and Local AI (Ollama) require you to supply your own API key or local Ollama server.
