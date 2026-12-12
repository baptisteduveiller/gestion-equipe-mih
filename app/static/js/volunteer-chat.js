// Chat d'une tâche, côté bénévole (smartphone)
let vSocket = null;

function vEscape(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function vAppend(msg) {
  const box = document.getElementById("v-chat-messages");
  const mine = msg.user_id === window.CURRENT_USER_ID;
  const time = new Date(msg.created_at + (msg.created_at.endsWith("Z") ? "" : "Z"))
    .toLocaleString("fr-BE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  const div = document.createElement("div");
  div.className = "v-msg" + (mine ? " v-msg--me" : "");
  div.innerHTML = `<small>${mine ? "Moi" : vEscape(msg.author_name)} · ${time}</small>${vEscape(msg.content)}`;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

bindMuteButton(document.getElementById("v-mute"), window.TASK_ID);

async function vMarkRead() {
  try { await apiFetch(`/api/v/tasks/${window.TASK_ID}/read`, { method: "POST" }); } catch (e) {}
}

function vConnect() {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  vSocket = new WebSocket(`${proto}//${window.location.host}/ws/v/task/${window.TASK_ID}`);
  vSocket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "message" && data.message.task_id === window.TASK_ID) {
      vAppend(data.message);
      vMarkRead();
    }
  };
  vSocket.onclose = (e) => { if (e.code !== 4403 && e.code !== 4401) setTimeout(vConnect, 2000); };
}

async function vSetupPush() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) return;
  try {
    const reg = await navigator.serviceWorker.ready;
    if (await reg.pushManager.getSubscription()) return;
    if (Notification.permission === "denied") return;
    const perm = await Notification.requestPermission();
    if (perm !== "granted") return;
    const { publicKey } = await apiFetch("/api/push/vapid-public-key");
    const padding = "=".repeat((4 - (publicKey.length % 4)) % 4);
    const raw = atob((publicKey + padding).replace(/-/g, "+").replace(/_/g, "/"));
    const sub = await reg.pushManager.subscribe({
      userVisibleOnly: true, applicationServerKey: Uint8Array.from([...raw].map(c => c.charCodeAt(0))),
    });
    await apiFetch("/api/push/subscribe", { method: "POST", body: JSON.stringify(sub.toJSON()) });
  } catch (e) { /* notifications indisponibles : on continue sans */ }
}

document.addEventListener("DOMContentLoaded", async () => {
  const messages = await apiFetch(`/api/v/tasks/${window.TASK_ID}/messages`);
  for (const m of messages) vAppend(m);
  vMarkRead();
  vConnect();
  document.getElementById("v-chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("v-chat-input");
    const content = input.value.trim();
    if (!content || !vSocket || vSocket.readyState !== WebSocket.OPEN) return;
    vSocket.send(JSON.stringify({ content }));
    input.value = "";
  });
  if (location.hash === "#chat") document.getElementById("chat").scrollIntoView();
  vSetupPush();
});
