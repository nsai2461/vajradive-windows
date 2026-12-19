let ENGINE = "http://127.0.0.1:19840";
let ENGINE_TOKEN = "";
let emergencyStopped = false;
let currentSettings = {};

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (ENGINE_TOKEN) headers["Authorization"] = `Bearer ${ENGINE_TOKEN}`;
  const res = await fetch(`${ENGINE}${path}`, {
    ...options,
    headers,
  });
  return res.json();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

// Navigation
document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.dataset.view;
    document.getElementById(`view-${target}`).classList.add("active");
    if (target === "workspace") {
      refreshWindows();
      browseFiles();
    } else if (target === "history") {
      refreshHistory();
    } else if (target === "settings") {
      refreshStatus();
    }
  });
});

// Window Controls
document.getElementById("btn-min").addEventListener("click", () => window.vajradive?.minimize());
document.getElementById("btn-max").addEventListener("click", () => window.vajradive?.maximize());
document.getElementById("btn-close").addEventListener("click", () => window.vajradive?.closeToTray());

// Emergency Stop
const estopBtn = document.getElementById("btn-emergency-stop");
const estopLabel = document.getElementById("estop-label");

async function toggleEmergencyStop() {
  if (emergencyStopped) {
    await api("/api/resume", { method: "POST", body: "{}" });
  } else {
    await api("/api/emergency-stop", { method: "POST", body: JSON.stringify({ reason: "User clicked Emergency Stop" }) });
  }
  await refreshStatus();
}
estopBtn.addEventListener("click", toggleEmergencyStop);

function updateEmergencyUI(stopped) {
  emergencyStopped = Boolean(stopped);
  const pill = document.getElementById("engine-status");
  if (emergencyStopped) {
    estopBtn.classList.add("active");
    estopLabel.textContent = "RESUME AUTOMATION";
    pill.textContent = "EMERGENCY STOPPED";
    pill.className = "status-pill status-stopped";
  } else {
    estopBtn.classList.remove("active");
    estopLabel.textContent = "EMERGENCY STOP";
    pill.textContent = "Windows Engine Online";
    pill.className = "status-pill status-online";
  }
}

// Screen Preview
async function refreshScreenshot() {
  try {
    const data = await api("/api/screenshot");
    if (data.ok && data.image_b64) {
      document.getElementById("screen-preview-img").src = `data:image/jpeg;base64,${data.image_b64}`;
      document.getElementById("screen-res").textContent = `${data.display_width}x${data.display_height}`;
      document.getElementById("preview-overlay").textContent = `Live ${data.width}x${data.height}`;
    }
  } catch (_) {}
}
document.getElementById("btn-refresh-screen").addEventListener("click", refreshScreenshot);

// Chat & Approval Controls
function appendMessage(role, text, actions = []) {
  const container = document.getElementById("chat-messages");
  const msg = document.createElement("div");
  msg.className = `msg msg-${role}`;

  const avatar = document.createElement("div");
  avatar.className = "msg-avatar";
  avatar.textContent = role === "user" ? "U" : "V";

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.innerHTML = `<p>${escapeHtml(text)}</p>`;

  if (role === "assistant" && actions.length > 0) {
    const box = document.createElement("div");
    box.className = "approval-box";
    const needsApproval = currentSettings.require_approval !== false;
    box.innerHTML = `
      <div class="approval-title">${needsApproval ? "APPROVAL REQUIRED — Proposed Windows Actions" : "Proposed Actions"}</div>
      ${actions.map((a) => `<div class="approval-action-item">• <strong>${escapeHtml(a.type)}</strong>: ${escapeHtml(a.description || JSON.stringify(a))}</div>`).join("")}
      <div class="approval-btns">
        <button class="btn-primary btn-sm btn-approve">Approve &amp; Execute</button>
        <button class="btn-ghost btn-sm btn-deny">Deny</button>
      </div>
    `;
    const approveBtn = box.querySelector(".btn-approve");
    const denyBtn = box.querySelector(".btn-deny");
    approveBtn.addEventListener("click", async () => {
      approveBtn.disabled = true;
      approveBtn.textContent = "Executing...";
      const res = await api("/api/execute", { method: "POST", body: JSON.stringify({ actions, approved: true }) });
      box.querySelector(".approval-btns").innerHTML = res.ok
        ? `<span class="meta-badge">Executed (${actions.length} action${actions.length > 1 ? "s" : ""})</span>`
        : `<span class="status-pill status-stopped">${escapeHtml(res.results?.[0]?.error || "Blocked / Failed")}</span>`;
      refreshScreenshot();
      refreshStatus();
    });
    denyBtn.addEventListener("click", () => {
      box.querySelector(".approval-btns").innerHTML = `<span class="muted-text">Denied by user.</span>`;
    });
    bubble.appendChild(box);
  }

  msg.appendChild(avatar);
  msg.appendChild(bubble);
  container.appendChild(msg);
  container.scrollTop = container.scrollHeight;
}

async function sendChat(promptText) {
  const input = document.getElementById("chat-input");
  const prompt = (promptText ?? input.value).trim();
  if (!prompt) return;
  if (!promptText) input.value = "";

  appendMessage("user", prompt);
  const [provider, model] = document.getElementById("model-selector").value.split("|");

  try {
    const res = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ prompt, provider, model }),
    });
    if (res.ok) {
      appendMessage("assistant", res.reply, res.actions || []);
      if (res.screenshot) {
        document.getElementById("screen-preview-img").src = `data:image/jpeg;base64,${res.screenshot}`;
      }
    } else {
      appendMessage("assistant", `Error: ${res.error || "Request failed"}`);
    }
  } catch (err) {
    appendMessage("assistant", `Engine error: ${err.message}`);
  }
  refreshStatus();
}

document.getElementById("btn-send").addEventListener("click", () => sendChat());
document.getElementById("chat-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendChat();
});
document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => sendChat(chip.dataset.prompt));
});

// Voice Assistant
async function triggerVoiceListen() {
  const btn = document.getElementById("btn-voice");
  const orb = document.getElementById("voice-orb");
  const label = document.getElementById("voice-status-text");
  btn.classList.add("listening");
  orb.classList.add("listening");
  label.textContent = "Listening...";
  try {
    const res = await api("/api/voice/listen", { method: "POST", body: JSON.stringify({ timeout: 6 }) });
    if (res.ok && res.text) {
      document.getElementById("chat-input").value = res.text;
      await sendChat(res.text);
    } else if (res.error) {
      appendMessage("assistant", `Voice recognition: ${res.error}`);
    }
  } catch (err) {
    appendMessage("assistant", `Voice error: ${err.message}`);
  } finally {
    btn.classList.remove("listening");
    orb.classList.remove("listening");
    label.textContent = "Voice Ready";
  }
}
document.getElementById("btn-voice").addEventListener("click", triggerVoiceListen);
document.getElementById("voice-card").addEventListener("click", triggerVoiceListen);

// Windows & Files
async function refreshWindows() {
  const list = document.getElementById("windows-list");
  list.innerHTML = `<div class="muted-text">Loading windows...</div>`;
  try {
    const res = await api("/api/windows");
    list.innerHTML = "";
    (res.windows || []).forEach((w) => {
      const row = document.createElement("div");
      row.className = "list-row";
      row.innerHTML = `
        <div>
          <div class="list-row-title">${escapeHtml(w.title)}</div>
          <div class="list-row-sub">${escapeHtml(w.process_name)} • ${w.width}x${w.height}</div>
        </div>
        <div class="row-actions">
          <button class="btn-ghost btn-sm" data-act="focus">Focus</button>
          <button class="btn-ghost btn-sm" data-act="minimize">Min</button>
          <button class="btn-danger btn-sm" data-act="close">Close</button>
        </div>
      `;
      row.querySelectorAll("button").forEach((b) => {
        b.addEventListener("click", async () => {
          await api("/api/execute", {
            method: "POST",
            body: JSON.stringify({ type: "window", hwnd: w.hwnd, action: b.dataset.act, approved: true }),
          });
          setTimeout(refreshWindows, 250);
        });
      });
      list.appendChild(row);
    });
  } catch (err) {
    list.innerHTML = `<div class="muted-text">${escapeHtml(err.message)}</div>`;
  }
}
document.getElementById("btn-refresh-windows").addEventListener("click", refreshWindows);

async function browseFiles(pathVal) {
  const input = document.getElementById("file-path-input");
  const target = pathVal !== undefined ? pathVal : input.value.trim();
  const list = document.getElementById("files-list");
  try {
    const qs = target ? `?path=${encodeURIComponent(target)}` : "";
    const res = await api(`/api/files${qs}`);
    if (!res.ok) {
      list.innerHTML = `<div class="muted-text">${escapeHtml(res.error)}</div>`;
      return;
    }
    input.value = res.path;
    list.innerHTML = "";
    (res.items || []).forEach((item) => {
      const row = document.createElement("div");
      row.className = "list-row";
      row.innerHTML = `
        <div>
          <div class="list-row-title">${item.is_dir ? "📁" : "📄"} ${escapeHtml(item.name)}</div>
        </div>
        <div class="row-actions">
          ${item.is_dir ? `<button class="btn-ghost btn-sm btn-open-dir">Open</button>` : ""}
        </div>
      `;
      const openBtn = row.querySelector(".btn-open-dir");
      if (openBtn) openBtn.addEventListener("click", () => browseFiles(item.path));
      list.appendChild(row);
    });
  } catch (err) {
    list.innerHTML = `<div class="muted-text">${escapeHtml(err.message)}</div>`;
  }
}
document.getElementById("btn-browse-path").addEventListener("click", () => browseFiles());
document.getElementById("btn-open-explorer").addEventListener("click", async () => {
  const p = document.getElementById("file-path-input").value.trim();
  await api("/api/execute", { method: "POST", body: JSON.stringify({ type: "navigate_folder", path: p, approved: true }) });
});

// History
async function refreshHistory() {
  const list = document.getElementById("history-list");
  const res = await api("/api/history");
  const items = (res.history || []).slice().reverse();
  if (items.length === 0) {
    list.innerHTML = `<div class="muted-text">No tasks recorded yet.</div>`;
    return;
  }
  list.innerHTML = items
    .map(
      (h) => `
    <div class="list-row" style="flex-direction: column; align-items: flex-start;">
      <div class="list-row-sub">${escapeHtml(h.timestamp)} • ${escapeHtml(h.provider)}:${escapeHtml(h.model)}</div>
      <div class="list-row-title">${escapeHtml(h.prompt)}</div>
      <div class="muted-text">${escapeHtml(h.reply)}</div>
    </div>
  `
    )
    .join("");
}
document.getElementById("btn-clear-history").addEventListener("click", async () => {
  await api("/api/history/clear", { method: "POST", body: "{}" });
  refreshHistory();
});

// Settings & Credentials
document.querySelectorAll(".save-cred").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const provider = btn.dataset.provider;
    const secret = document.getElementById(`key-${provider}`).value.trim();
    await api("/api/credentials", { method: "POST", body: JSON.stringify({ provider, secret }) });
    document.getElementById(`key-${provider}`).value = "";
    refreshStatus();
  });
});

document.getElementById("btn-save-settings").addEventListener("click", async () => {
  const [provider, model] = document.getElementById("model-selector").value.split("|");
  const shortcut = document.getElementById("setting-shortcut").value.trim() || "CommandOrControl+Shift+Space";
  const payload = {
    provider,
    model,
    local_url: document.getElementById("local-url").value.trim(),
    local_model: document.getElementById("local-model").value.trim(),
    require_approval: document.getElementById("setting-approval").checked,
    tts_enabled: document.getElementById("setting-tts").checked,
    global_shortcut: shortcut,
  };
  await api("/api/settings", { method: "POST", body: JSON.stringify(payload) });
  await window.vajradive?.setShortcut(shortcut);
  const toast = document.getElementById("settings-saved-msg");
  toast.textContent = "Settings saved!";
  setTimeout(() => (toast.textContent = ""), 2500);
  refreshStatus();
});

document.getElementById("model-selector").addEventListener("change", async () => {
  const [provider, model] = document.getElementById("model-selector").value.split("|");
  await api("/api/settings", { method: "POST", body: JSON.stringify({ provider, model }) });
});

// Status & Activity Polling
async function refreshStatus() {
  try {
    const data = await api("/api/status");
    if (!data.ok) return;
    updateEmergencyUI(data.emergency_stopped);
    currentSettings = data.settings || {};

    // Sync credential badges
    for (const [prov, isSet] of Object.entries(data.credentials || {})) {
      const el = document.getElementById(`cred-status-${prov}`);
      if (el) {
        el.textContent = isSet ? "Stored in Vault" : "Not Set";
        el.className = `cred-pill ${isSet ? "set" : ""}`;
      }
    }

    // Sync activity panel
    const actList = document.getElementById("activity-list");
    actList.innerHTML = (data.activity || [])
      .slice()
      .reverse()
      .map(
        (a) => `
      <div class="activity-item ${escapeHtml(a.status)}">
        <span><strong>${escapeHtml(a.kind.toUpperCase())}</strong>: ${escapeHtml(a.message)}</span>
        <span class="activity-time">${escapeHtml(a.timestamp)}</span>
      </div>
    `
      )
      .join("");
  } catch (_) {}
}

async function boot() {
  if (window.vajradive?.getEngineAuth) {
    const auth = await window.vajradive.getEngineAuth();
    ENGINE = auth.url;
    ENGINE_TOKEN = auth.token;
  } else if (window.vajradive?.getEngineUrl) {
    ENGINE = await window.vajradive.getEngineUrl();
  }
  window.vajradive?.onTriggerVoice(() => triggerVoiceListen());
  window.vajradive?.onEmergencyStop(() => refreshStatus());

  // Wait for Python engine to become ready
  for (let i = 0; i < 30; i++) {
    try {
      const h = await api("/api/health");
      if (h.ok) break;
    } catch (_) {}
    await new Promise((r) => setTimeout(r, 400));
  }

  await refreshStatus();
  if (currentSettings.provider && currentSettings.model) {
    const sel = document.getElementById("model-selector");
    const val = `${currentSettings.provider}|${currentSettings.model}`;
    if ([...sel.options].some((o) => o.value === val)) sel.value = val;
    document.getElementById("setting-approval").checked = currentSettings.require_approval !== false;
    document.getElementById("setting-tts").checked = Boolean(currentSettings.tts_enabled);
    if (currentSettings.local_url) document.getElementById("local-url").value = currentSettings.local_url;
    if (currentSettings.local_model) document.getElementById("local-model").value = currentSettings.local_model;
    if (currentSettings.global_shortcut) document.getElementById("setting-shortcut").value = currentSettings.global_shortcut;
  }

  await refreshScreenshot();
  setInterval(refreshStatus, 2500);
  setInterval(refreshScreenshot, 3500);
}

boot();
