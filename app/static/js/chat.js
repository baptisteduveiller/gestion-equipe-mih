let chatSocket = null;
let currentChannelTaskId = window.INITIAL_TASK_ID || null;

function wsProtocol() { return window.location.protocol === "https:" ? "wss:" : "ws:"; }

function connectChat() {
  const projectId = window.CURRENT_PROJECT_ID;
  chatSocket = new WebSocket(`${wsProtocol()}//${window.location.host}/ws/chat/${projectId}`);
  chatSocket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "message") {
      const msg = data.message;
      if ((msg.task_id || null) === currentChannelTaskId) {
        appendMessage(msg);
        markChannelRead(currentChannelTaskId);
      } else {
        loadChannels();
      }
      if (msg.mentions && msg.mentions.includes(window.CURRENT_USER_ID)) {
        loadUnreadMentions();
      }
      if (msg.user_id === window.CURRENT_USER_ID && msg.mentions && msg.mentions.length > 0) {
        const names = msg.mentions
          .map(uid => (window.CURRENT_USERS || []).find(u => u.id === uid))
          .filter(Boolean)
          .map(u => u.name);
        if (names.length) showToast(`🔔 ${names.join(", ")} ${names.length > 1 ? "ont été notifié(e)s" : "a été notifié(e)"} de votre mention.`);
      }
    }
  };
  chatSocket.onclose = () => setTimeout(connectChat, 2000);
}

function appendMessage(msg) {
  const container = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.style.marginBottom = "10px";
  const isMe = msg.user_id === window.CURRENT_USER_ID;
  const time = new Date(msg.created_at).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  div.innerHTML = `
    <div style="font-size:12px;color:var(--text-muted)">${isMe ? "Vous" : escapeHtml(msg.author_name)} · ${time}</div>
    <div>${linkifyMentions(escapeHtml(msg.content))}</div>
  `;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function escapeHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function linkifyMentions(text) {
  return text.replace(/@([A-Za-zÀ-ÿ]+)/g, '<strong style="color:var(--primary)">@$1</strong>');
}

async function loadMessages(taskId) {
  const url = taskId ? `/api/chat/messages?task_id=${taskId}` : "/api/chat/messages";
  const messages = await apiFetch(url);
  const container = document.getElementById("chat-messages");
  container.innerHTML = "";
  for (const m of messages) appendMessage(m);
}

async function loadUnreadMentions() {
  const mentions = await apiFetch("/api/chat/unread-mentions");
  const box = document.getElementById("unread-mentions-box");
  if (mentions.length === 0) { box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  document.getElementById("unread-mentions-list").innerHTML = mentions.map(m => `
    <div class="flex between" style="padding:4px 0">
      <span>${escapeHtml(m.author_name)}${m.task_name ? " dans " + escapeHtml(m.task_name) : " (général)"} : ${escapeHtml(m.content.slice(0, 80))}</span>
      <button type="button" class="secondary" onclick="goToMention(${m.mention_id}, ${m.task_id || "null"})">Voir</button>
    </div>
  `).join("");
}

async function goToMention(mentionId, taskId) {
  await apiFetch(`/api/chat/mentions/${mentionId}/read`, { method: "POST" });
  switchChannel(taskId, taskId ? "Tâche" : "Chat général");
  loadUnreadMentions();
}

// ---- Onglets de canaux (Général + un par tâche ayant une conversation),
// avec indicateur de non-lu par canal ----
let chatChannels = [];

function channelLabel(c) {
  return c.task_id ? "📌 " + (c.task_name || "Tâche") : "💬 Général";
}

function renderChannelTabs() {
  const bar = document.getElementById("chat-channels-bar");
  bar.innerHTML = "";
  for (const c of chatChannels) {
    const btn = document.createElement("button");
    btn.className = "secondary chat-channel-btn" + ((c.task_id || null) === currentChannelTaskId ? " active" : "");
    btn.dataset.taskId = c.task_id || "";
    btn.innerHTML = escapeHtml(channelLabel(c)) + (c.unread ? '<span class="chat-channel-unread-dot"></span>' : "");
    btn.addEventListener("click", () => switchChannel(c.task_id, c.task_name));
    bar.appendChild(btn);
  }
}

async function loadChannels() {
  chatChannels = await apiFetch("/api/chat/channels");
  if (currentChannelTaskId && !chatChannels.some(c => c.task_id === currentChannelTaskId)) {
    chatChannels.push({ task_id: currentChannelTaskId, task_name: window.INITIAL_TASK_NAME || "Tâche", last_message_at: null, unread: false });
  }
  renderChannelTabs();
}

async function markChannelRead(taskId) {
  await apiFetch("/api/chat/channels/read", { method: "POST", body: JSON.stringify({ task_id: taskId }) });
  const c = chatChannels.find(c => (c.task_id || null) === (taskId || null));
  if (c) c.unread = false;
  renderChannelTabs();
}

function switchChannel(taskId, taskName) {
  currentChannelTaskId = taskId || null;
  if (!chatChannels.some(c => c.task_id === currentChannelTaskId)) {
    chatChannels.push({ task_id: currentChannelTaskId, task_name: taskName, last_message_at: null, unread: false });
  }
  renderChannelTabs();
  loadMessages(currentChannelTaskId);
  markChannelRead(currentChannelTaskId);
}

async function setupPush() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) return;
  try {
    const reg = await navigator.serviceWorker.ready;
    const existing = await reg.pushManager.getSubscription();
    if (existing) return;
    if (Notification.permission === "denied") return;
    const perm = await Notification.requestPermission();
    if (perm !== "granted") return;
    const { publicKey } = await apiFetch("/api/push/vapid-public-key");
    const sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey),
    });
    await apiFetch("/api/push/subscribe", { method: "POST", body: JSON.stringify(sub.toJSON()) });
  } catch (e) { /* push non disponible, on continue sans */ }
}

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  return Uint8Array.from([...rawData].map(c => c.charCodeAt(0)));
}

document.addEventListener("DOMContentLoaded", async () => {
  const pdata = await apiFetch("/api/gantt-data");
  window.CURRENT_PROJECT_ID = pdata.project.id;
  connectChat();
  await loadChannels();
  loadMessages(currentChannelTaskId);
  markChannelRead(currentChannelTaskId);
  loadUnreadMentions();
  setupPush();

  document.getElementById("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("chat-input");
    const content = input.value.trim();
    if (!content) return;
    chatSocket.send(JSON.stringify({ content, task_id: currentChannelTaskId }));
    input.value = "";
    hideMentionSuggestions();
  });

  setupMentionAutocomplete();
});

// ---- Autocomplétion des mentions (@nom) ----
function setupMentionAutocomplete() {
  const input = document.getElementById("chat-input");
  input.addEventListener("input", () => {
    const match = currentMentionQuery(input);
    if (match === null) { hideMentionSuggestions(); return; }
    showMentionSuggestions(match, input);
  });
  input.addEventListener("keydown", (e) => {
    const box = document.getElementById("mention-suggestions");
    if (box.classList.contains("hidden")) return;
    const items = [...box.querySelectorAll(".mention-suggestion-item")];
    if (!items.length) return;
    let idx = items.findIndex(it => it.classList.contains("active"));
    if (e.key === "ArrowDown") { e.preventDefault(); idx = (idx + 1) % items.length; }
    else if (e.key === "ArrowUp") { e.preventDefault(); idx = (idx - 1 + items.length) % items.length; }
    else if (e.key === "Enter" || e.key === "Tab") {
      if (idx >= 0) { e.preventDefault(); items[idx].click(); return; }
      return;
    } else if (e.key === "Escape") { hideMentionSuggestions(); return; }
    else return;
    items.forEach(it => it.classList.remove("active"));
    items[idx].classList.add("active");
  });
  document.addEventListener("click", (e) => {
    if (e.target.id !== "chat-input") hideMentionSuggestions();
  });
}

function currentMentionQuery(input) {
  const pos = input.selectionStart;
  const before = input.value.slice(0, pos);
  const match = before.match(/@([A-Za-zÀ-ÿ]*)$/);
  return match ? match[1] : null;
}

function showMentionSuggestions(query, input) {
  const box = document.getElementById("mention-suggestions");
  const matches = (window.CURRENT_USERS || []).filter(u =>
    u.name.toLowerCase().startsWith(query.toLowerCase()) && u.id !== window.CURRENT_USER_ID
  );
  if (matches.length === 0) { hideMentionSuggestions(); return; }
  box.innerHTML = matches.map((u, i) => `
    <div class="mention-suggestion-item${i === 0 ? " active" : ""}" data-name="${u.name}"
         style="padding:6px 10px;cursor:pointer;border-radius:4px" onclick="applyMentionSuggestion(this)">
      ${u.name}
    </div>
  `).join("");
  box.classList.remove("hidden");
}

function applyMentionSuggestion(el) {
  const input = document.getElementById("chat-input");
  const pos = input.selectionStart;
  const before = input.value.slice(0, pos).replace(/@([A-Za-zÀ-ÿ]*)$/, "@" + el.dataset.name + " ");
  const after = input.value.slice(pos);
  input.value = before + after;
  input.focus();
  hideMentionSuggestions();
}

function hideMentionSuggestions() {
  document.getElementById("mention-suggestions").classList.add("hidden");
}
