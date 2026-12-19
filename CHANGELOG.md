# Changelog

## [2.0.0-preview] — 2026-12-19
### VajraDive 2.0 (Windows 10/11 x64 Native Release)
- **Windows-Only Architecture:** Converted from Freefall `0.3.0`, removing all macOS SwiftUI/AppKit/Quartz/ScreenCaptureKit and Linux components.
- **VajraDive Dark UI:** Built an Electron x64 desktop application with custom titlebar, Model Selector, Chat, Voice Assistant, Live Screen Preview, AI Activity Panel, Windows & Files Navigator, Task History, Settings Dashboard, System Tray, and Global Shortcuts.
- **Windows Native Engine:** Bundled Python engine (`vajradive-engine.exe` via PyInstaller) with Win32 `SendInput`, `mss` DPI-aware screen capture, Windows Credential Manager vault, Win32 window management, and Windows `System.Speech` / `SAPI.SpVoice` voice support.
- **Security Hardening:** Added per-session 256-bit Bearer token auth on `127.0.0.1`, removed wildcard CORS, enforced `403` server-side approval gate for consequential actions, and added HTTP `429` rate-limit backoff.
- **Packaging:** Added NSIS installer (`VajraDive-Setup.exe`) and Portable ZIP (`VajraDive-2.0.0-x64.zip`).

### Attribution
Derived from **Freefall** (`0.3.0`, MIT License). See `LICENSE`.
