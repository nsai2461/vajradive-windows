# Installing VajraDive 2.0 (Windows 10 / 11 x64)

## System Requirements
- **Operating System:** Windows 10 (1903+) or Windows 11, **64-bit (x64)**
- **RAM:** 4 GB minimum (8 GB recommended; 16 GB+ if running local vision models via Ollama)
- **Disk Space:** ~350 MB free
- **Optional:** Microphone for Windows Speech Recognition voice input; internet connection for cloud AI providers (Anthropic, OpenAI, Google Gemini) or local Ollama/LM Studio server.
- **No Python or Node.js required:** All runtime dependencies are bundled inside the installer and portable archive.

---

## Option 1: Windows Installer (`VajraDive-Setup.exe`)
1. Download **`VajraDive-Setup.exe`** from the GitHub Release page.
2. Double-click `VajraDive-Setup.exe`.
   > **Note on Windows SmartScreen:** VajraDive `v2.0.0-preview` is currently **unsigned**. If Windows SmartScreen displays *"Windows protected your PC"*, click **More info** → **Run anyway**.
3. Follow the setup wizard:
   - Choose your installation directory.
   - Select **Create Desktop Shortcut** (optional).
   - Start Menu shortcut is created automatically.
4. Launch **VajraDive** from the Start Menu or Desktop shortcut.

### Uninstalling
- Open **Windows Settings → Apps → Installed apps → VajraDive 2.0 → Uninstall**, or run `Uninstall VajraDive.exe` from the installation folder.

---

## Option 2: Portable ZIP (`VajraDive-2.0.0-x64.zip`)
1. Download **`VajraDive-2.0.0-x64.zip`**.
2. Extract the archive to any folder (e.g., `C:\Tools\VajraDive\`).
3. Run **`VajraDive.exe`**.
4. Settings and task history are stored in `%APPDATA%\VajraDive\`; API keys are stored encrypted in **Windows Credential Manager**.
