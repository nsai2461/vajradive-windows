const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("vajradive", {
  getEngineUrl: () => ipcRenderer.invoke("app:engine-url"),
  getEngineAuth: () => ipcRenderer.invoke("app:engine-auth"),
  minimize: () => ipcRenderer.invoke("window:minimize"),
  maximize: () => ipcRenderer.invoke("window:maximize"),
  closeToTray: () => ipcRenderer.invoke("window:close"),
  quit: () => ipcRenderer.invoke("window:quit"),
  setShortcut: (shortcut) => ipcRenderer.invoke("app:set-shortcut", shortcut),
  onTriggerVoice: (cb) => ipcRenderer.on("vajra:trigger-voice", cb),
  onEmergencyStop: (cb) => ipcRenderer.on("vajra:emergency-stop", cb),
});
