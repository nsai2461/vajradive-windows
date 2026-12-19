# Security Policy — VajraDive 2.0

## Security Architecture
VajraDive 2.0 runs desktop automation on Windows 10/11 and enforces the following protections:

1. **Windows Credential Manager Storage**
   - API keys (`anthropic`, `openai`, `gemini`, `local`) are stored in the native **Windows Credential Vault** (`advapi32.dll` `CredWriteW` / `CredReadW` / `CredDeleteW`) under `VajraDive/<provider>`. Keys are never written to `settings.json` or `history.json`.
2. **Local Engine Loopback & Token Authentication**
   - The local Python engine binds exclusively to `127.0.0.1` (loopback only; unreachable from external network interfaces).
   - On startup, Electron generates a 256-bit random `VAJRADIVE_API_TOKEN` passed via environment variable to the engine and via IPC to the renderer. All `/api/*` endpoints (except `/api/health`) require `Authorization: Bearer <token>` verified with `hmac.compare_digest`.
   - Wildcard CORS (`Access-Control-Allow-Origin: *`) is disabled so external browser tabs cannot call the local control API.
3. **Electron Renderer Isolation**
   - `contextIsolation: true` and `nodeIntegration: false` are enforced in `BrowserWindow`. Only explicit IPC methods are exposed via `contextBridge` in `electron/preload.js`.
4. **Consequential Action Approval Gate & Emergency Stop**
   - When `require_approval` is enabled (default), `/api/execute` rejects consequential actions with HTTP `403` unless `approved: true` is explicitly sent from user approval.
   - Emergency Stop (`Esc` double-tap, `Ctrl+Shift+Esc`, Tray, or UI button) immediately halts all execution.

## Reporting Vulnerabilities
Please report security issues privately via GitHub Security Advisories on the `vajradive-windows` repository.
