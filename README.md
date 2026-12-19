# VajraDive 2.0 — Windows AI Desktop Assistant

**VajraDive 2.0** is a native Windows 10 and Windows 11 (64-bit) AI desktop assistant with voice interaction, live screen understanding, safe computer control, Windows Credential Manager integration, and support for Anthropic Claude, OpenAI, Google Gemini, Local AI (Ollama / LM Studio), and offline Demo mode.

## Features
- **Native Windows 10/11 x64 App:** Premium dark Electron UI with custom titlebar, System Tray, and Global Shortcuts (`Ctrl+Shift+Space` to activate, `Ctrl+Shift+Esc` or double-`Esc` for Emergency Stop).
- **Multi-Provider AI & Vision:** Anthropic Claude, OpenAI GPT-4o, Google Gemini, Local AI (Ollama / LM Studio), and offline Demo mode.
- **Screen Understanding & Preview:** DPI-aware Windows screen capture (`mss`) with live preview and AI Activity Panel.
- **Safe Computer Control:** Win32 `SendInput` mouse & keyboard automation, application launching, window management, browser navigation, and file/folder browsing — with explicit **user approval** required for all consequential actions.
- **Windows-Native Security:** API keys stored in **Windows Credential Manager**, per-session 256-bit Bearer token auth on `127.0.0.1`, Electron `contextIsolation`, and server-side approval enforcement.
- **Voice Interaction:** Windows `System.Speech.Recognition` microphone input and `SAPI.SpVoice` text-to-speech.

## Quick Install
- **Installer:** Download **`VajraDive-Setup.exe`** from Releases and run it (creates Start Menu shortcut, optional Desktop shortcut, and Uninstaller).
- **Portable:** Download **`VajraDive-2.0.0-x64.zip`**, extract, and run **`VajraDive.exe`**.

See [INSTALLATION.md](INSTALLATION.md), [USER_GUIDE.md](USER_GUIDE.md), [SECURITY.md](SECURITY.md), and [CHANGELOG.md](CHANGELOG.md).

## Attribution & License
VajraDive 2.0 is derived from the open-source **Freefall** project (`0.3.0`, MIT License) and converted into a dedicated Windows-only desktop application. See [LICENSE](LICENSE).
