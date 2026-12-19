const { app, BrowserWindow, Tray, Menu, globalShortcut, ipcMain, nativeImage } = require("electron");
const path = require("path");
const fs = require("fs");
const http = require("http");
const crypto = require("crypto");
const { spawn } = require("child_process");

const ENGINE_PORT = 19840;
const ENGINE_URL = `http://127.0.0.1:${ENGINE_PORT}`;
const ENGINE_TOKEN = crypto.randomBytes(32).toString("hex");

let mainWindow = null;
let tray = null;
let engineProc = null;
let isQuitting = false;
let currentShortcut = "CommandOrControl+Shift+Space";

function resolveIconPath() {
  const prodIcon = path.join(process.resourcesPath, "build", "icon.ico");
  const devIcon = path.join(__dirname, "..", "build", "icon.ico");
  return fs.existsSync(prodIcon) ? prodIcon : devIcon;
}

function startEngine() {
  const packagedExe = path.join(process.resourcesPath, "engine", "vajradive-engine.exe");
  const baseEnv = { ...process.env, VAJRADIVE_API_TOKEN: ENGINE_TOKEN };
  if (app.isPackaged && fs.existsSync(packagedExe)) {
    engineProc = spawn(packagedExe, [String(ENGINE_PORT)], {
      env: baseEnv,
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
    });
  } else {
    const repoRoot = path.resolve(__dirname, "..", "..");
    const env = { ...baseEnv, PYTHONPATH: path.join(repoRoot, "src") };
    engineProc = spawn("python", ["-m", "vajradive.desktop_server", String(ENGINE_PORT)], {
      cwd: repoRoot,
      env,
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
    });
  }

  engineProc.on("error", (err) => {
    console.error("Failed to start VajraDive engine:", err);
  });
}

function stopEngine() {
  if (engineProc && !engineProc.killed) {
    try {
      engineProc.kill();
    } catch (_) {}
    engineProc = null;
  }
}

function postEngine(endpoint, payload = {}) {
  return new Promise((resolve) => {
    const data = JSON.stringify(payload);
    const req = http.request(
      `${ENGINE_URL}${endpoint}`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(data),
          "Authorization": `Bearer ${ENGINE_TOKEN}`,
        },
        timeout: 2000,
      },
      (res) => {
        res.resume();
        resolve(res.statusCode < 400);
      }
    );
    req.on("error", () => resolve(false));
    req.write(data);
    req.end();
  });
}

function createWindow() {
  const iconPath = resolveIconPath();
  mainWindow = new BrowserWindow({
    width: 1320,
    height: 840,
    minWidth: 1024,
    minHeight: 680,
    frame: false,
    backgroundColor: "#0b0e14",
    icon: iconPath,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.loadFile(path.join(__dirname, "..", "renderer", "index.html"));

  mainWindow.once("ready-to-show", () => {
    mainWindow.show();
  });

  mainWindow.on("close", (event) => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });
}

function createTray() {
  const iconPath = resolveIconPath();
  const icon = nativeImage.createFromPath(iconPath);
  tray = new Tray(icon);
  tray.setToolTip("VajraDive 2.0 — Windows AI Assistant");

  const contextMenu = Menu.buildFromTemplate([
    {
      label: "Open VajraDive",
      click: () => {
        if (mainWindow) {
          mainWindow.show();
          mainWindow.focus();
        }
      },
    },
    {
      label: "Voice Assistant (Ctrl+Shift+Space)",
      click: () => {
        if (mainWindow) {
          mainWindow.show();
          mainWindow.focus();
          mainWindow.webContents.send("vajra:trigger-voice");
        }
      },
    },
    { type: "separator" },
    {
      label: "Emergency Stop (Ctrl+Shift+Esc)",
      click: async () => {
        await postEngine("/api/emergency-stop", { reason: "System Tray Emergency Stop" });
        if (mainWindow) mainWindow.webContents.send("vajra:emergency-stop");
      },
    },
    { type: "separator" },
    {
      label: "Quit VajraDive",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);

  tray.setContextMenu(contextMenu);
  tray.on("click", () => {
    if (!mainWindow) return;
    if (mainWindow.isVisible()) {
      mainWindow.focus();
    } else {
      mainWindow.show();
    }
  });
}

function registerShortcuts(shortcut) {
  globalShortcut.unregisterAll();
  currentShortcut = shortcut || currentShortcut;
  try {
    globalShortcut.register(currentShortcut, () => {
      if (!mainWindow) return;
      if (mainWindow.isVisible() && mainWindow.isFocused()) {
        mainWindow.webContents.send("vajra:trigger-voice");
      } else {
        mainWindow.show();
        mainWindow.focus();
        mainWindow.webContents.send("vajradive:focus");
      }
    });
  } catch (err) {
    console.error("Failed to register global shortcut:", err);
  }

  try {
    globalShortcut.register("CommandOrControl+Shift+Escape", async () => {
      await postEngine("/api/emergency-stop", { reason: "Global Shortcut Ctrl+Shift+Esc" });
      if (mainWindow) mainWindow.webContents.send("vajra:emergency-stop");
    });
  } catch (_) {}
}

ipcMain.handle("window:minimize", () => mainWindow && mainWindow.minimize());
ipcMain.handle("window:maximize", () => {
  if (!mainWindow) return;
  if (mainWindow.isMaximized()) mainWindow.unmaximize();
  else mainWindow.maximize();
});
ipcMain.handle("window:close", () => mainWindow && mainWindow.hide());
ipcMain.handle("window:quit", () => {
  isQuitting = true;
  app.quit();
});
ipcMain.handle("app:engine-url", () => ENGINE_URL);
ipcMain.handle("app:engine-auth", () => ({ url: ENGINE_URL, token: ENGINE_TOKEN }));
ipcMain.handle("app:set-shortcut", (_evt, shortcut) => {
  registerShortcuts(shortcut);
  return true;
});

app.whenReady().then(() => {
  startEngine();
  createWindow();
  createTray();
  registerShortcuts(currentShortcut);
});

app.on("before-quit", () => {
  isQuitting = true;
  globalShortcut.unregisterAll();
  stopEngine();
});

app.on("window-all-closed", () => {
  // Keep running in system tray on Windows
});
