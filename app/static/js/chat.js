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
      }
      if (msg.mentions && msg.mentions.includes(window.CURRENT_USER_ID)) {
        loadUnreadMentions();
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

function switchChannel(taskId, taskName) {
  currentChannelTaskId = taskId || null;
  document.querySelectorAll(".chat-channel-btn").forEach(b => b.classList.remove("active"));
  let btn = document.querySelector(`.chat-channel-btn[data-task-id="${taskId || ""}"]`);
  if (!btn && taskId) {
    btn = document.createElement("button");
    btn.className = "secondary chat-channel-btn active";
    btn.dataset.taskId = taskId;
    btn.textContent = "📌 " + taskName;
    btn.addEventListener("click", () => switchChannel(taskId, taskName));
    document.querySelector(".flex.wrap.mb").appendChild(btn);
  } else if (btn) {
    btn.classList.add("active");
  }
  loadMessages(taskId);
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
  document.querySelectorAll(".chat-channel-btn").forEach(btn => {
    btn.addEventListener("click", () => switchChannel(btn.dataset.taskId ? parseInt(btn.dataset.taskId) : null, btn.dataset.taskName));
  });
  loadMessages(currentChannelTaskId);
  loadUnreadMentions();
  setupPush();

  document.getElementById("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("chat-input");
    const content = input.value.trim();
    if (!content) return;
    chatSocket.send(JSON.stringify({ content, task_id: currentChannelTaskId }));
    input.value = "";
  });
});
