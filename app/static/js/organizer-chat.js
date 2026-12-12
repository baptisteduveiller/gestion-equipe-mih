// Chat de l'équipe sur téléphone (organisateurs). Mêmes API et WebSocket que sur ordinateur.
let mcSocket = null;
let mcTask = window.INITIAL_TASK_ID || null;
let mcChannels = [];

function cEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// La zone des messages occupe exactement la place libre entre le haut de page et la barre d'écriture.
function mcFit() {
  const box = document.getElementById("mc-messages");
  const bar = document.querySelector(".mc-bar");
  if (!box || !bar) return;
  box.style.maxHeight = "none";
  const free = bar.getBoundingClientRect().top - box.getBoundingClientRect().top - 28;
  box.style.maxHeight = Math.max(160, free) + "px";
  box.scrollTop = box.scrollHeight;
}
window.addEventListener("resize", mcFit);

function mcConnect() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  mcSocket = new WebSocket(`${proto}//${location.host}/ws/chat/${window.CURRENT_PROJECT_ID}`);
  mcSocket.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    if (data.type !== "message") return;
    const m = data.message;
    if ((m.task_id || null) === mcTask) { mcAppend(m); mcRead(mcTask); }
    else mcLoadChannels();
    if (m.mentions && m.mentions.includes(window.CURRENT_USER_ID)) mcLoadMentions();
  };
  mcSocket.onclose = () => setTimeout(mcConnect, 2000);
}

function mcAppend(m) {
  const box = document.getElementById("mc-messages");
  const empty = box.querySelector(".mc-empty"); if (empty) empty.remove();
  const me = m.user_id === window.CURRENT_USER_ID;
  const time = new Date(m.created_at).toLocaleString("fr-BE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  const div = document.createElement("div");
  div.className = "v-msg" + (me ? " v-msg--me" : "");
  const text = cEsc(m.content).replace(/@([A-Za-zÀ-ÿ]+)/g, '<strong>@$1</strong>');
  div.innerHTML = `<small>${me ? "Toi" : cEsc(m.author_name)} · ${time}</small>${text}`;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

async function mcLoadMessages() {
  const msgs = await apiFetch(mcTask ? `/api/chat/messages?task_id=${mcTask}` : "/api/chat/messages");
  const box = document.getElementById("mc-messages");
  box.innerHTML = "";
  if (!msgs.length) box.innerHTML = '<div class="v-muted mc-empty" style="text-align:center;padding:24px 8px">Personne n\'a encore écrit ici. Lance la conversation !</div>';
  msgs.forEach(mcAppend);
}

function mcRenderMute() { bindMuteButton(document.getElementById("mc-mute"), mcTask); }

function mcRenderChannels() {
  mcRenderMute();
  const bar = document.getElementById("mc-channels");
  bar.innerHTML = mcChannels.map(c => {
    const active = (c.task_id || null) === mcTask;
    const label = c.task_id ? "📌 " + (c.task_name || "Tâche") : "💬 Général";
    return `<button type="button" class="mc-chip${active ? " active" : ""}" data-task="${c.task_id || ""}" data-name="${cEsc(c.task_name || "")}">${cEsc(label)}${c.unread && !active ? '<span class="mc-dot"></span>' : ""}</button>`;
  }).join("");
}

async function mcLoadChannels() {
  mcChannels = await apiFetch("/api/chat/channels");
  if (mcTask && !mcChannels.some(c => c.task_id === mcTask)) {
    mcChannels.push({ task_id: mcTask, task_name: window.INITIAL_TASK_NAME || "Tâche", unread: false });
  }
  mcRenderChannels();
}

async function mcRead(taskId) {
  try {
    await apiFetch("/api/chat/channels/read", { method: "POST", body: JSON.stringify({ task_id: taskId }) });
    const c = mcChannels.find(c => (c.task_id || null) === (taskId || null));
    if (c) { c.unread = false; mcRenderChannels(); }
  } catch (e) {}
}

async function mcSwitch(taskId, name) {
  mcTask = taskId || null;
  if (!mcChannels.some(c => (c.task_id || null) === mcTask)) mcChannels.push({ task_id: mcTask, task_name: name, unread: false });
  mcRenderChannels();
  await mcLoadMessages();
  mcRead(mcTask);
}

async function mcLoadMentions() {
  const list = await apiFetch("/api/chat/unread-mentions");
  const box = document.getElementById("mc-mentions");
  if (!list.length) { box.classList.add("hidden"); mcFit(); return; }
  box.classList.remove("hidden");
  const m = list[0];
  const more = list.length > 1 ? ` <span class="v-muted">(+${list.length - 1} autre${list.length > 2 ? "s" : ""})</span>` : "";
  box.innerHTML = `<strong>💌 On a pensé à toi</strong>${more}
    <div class="v-row" style="padding:6px 0 0;border:0">
      <span>${cEsc(m.author_name)}${m.task_name ? " · " + cEsc(m.task_name) : ""} : ${cEsc(m.content.slice(0, 80))}</span>
      <button type="button" class="v-link-btn mc-go" data-id="${m.mention_id}" data-task="${m.task_id || ""}" data-name="${cEsc(m.task_name || "")}">Voir</button>
    </div>`;
  mcFit();
}

document.addEventListener("click", async (e) => {
  const chip = e.target.closest(".mc-chip");
  if (chip) { mcSwitch(chip.dataset.task ? parseInt(chip.dataset.task) : null, chip.dataset.name); return; }
  const go = e.target.closest(".mc-go");
  if (go) {
    await apiFetch(`/api/chat/mentions/${go.dataset.id}/read`, { method: "POST" });
    await mcSwitch(go.dataset.task ? parseInt(go.dataset.task) : null, go.dataset.name);
    mcLoadMentions(); return;
  }
  const person = e.target.closest(".mc-person");
  if (person) {
    const input = document.getElementById("mc-input");
    input.value = input.value + (input.value && !input.value.endsWith(" ") ? " " : "") + "@" + person.dataset.name + " ";
    document.getElementById("mc-people").classList.add("hidden");
    input.focus(); return;
  }
  if (e.target.closest("#mc-at")) {
    const box = document.getElementById("mc-people");
    box.innerHTML = (window.CURRENT_USERS || []).filter(u => u.id !== window.CURRENT_USER_ID)
      .map(u => `<button type="button" class="mc-person" data-name="${cEsc(u.name)}">${cEsc(u.name)}</button>`).join("");
    box.classList.toggle("hidden");
  }
});

document.getElementById("mc-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = document.getElementById("mc-input");
  const content = input.value.trim();
  if (!content) return;
  if (!mcSocket || mcSocket.readyState !== 1) { showToast("On se reconnecte, réessaie dans une seconde."); return; }
  mcSocket.send(JSON.stringify({ content, task_id: mcTask }));
  input.value = "";
  document.getElementById("mc-people").classList.add("hidden");
});

(async () => {
  mcConnect();
  await mcLoadChannels();
  await mcLoadMessages();
  mcRead(mcTask);
  await mcLoadMentions();
  mcFit();
})();
