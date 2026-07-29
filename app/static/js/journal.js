let journalOffset = 0;
const JOURNAL_PAGE_SIZE = 50;

function journalLinkUrl(entry) {
  if (entry.link_type === "task") return `/suivi#task-${entry.link_id}`;
  if (entry.link_type === "volunteer") return `/ressources#volunteer-${entry.link_id}`;
  return null;
}

const JOURNAL_ACTION_ICONS = {
  task_created: "➕", task_updated: "✏️", task_deleted: "🗑️", task_moved: "↔️",
  task_shifted_domino: "⏩", dependency_added: "🔗", dependency_updated: "🔗", dependency_removed: "✂️",
  assignment_added: "👤", assignment_status_updated: "✅", assignment_removed: "👤",
  volunteer_created: "➕", volunteer_updated: "✏️", volunteer_deleted: "🗑️",
};

async function loadJournal(reset) {
  if (reset) journalOffset = 0;
  const data = await apiFetch(`/api/activity-log?offset=${journalOffset}&limit=${JOURNAL_PAGE_SIZE}`);
  const container = document.getElementById("journal-list");
  if (reset) container.innerHTML = "";

  if (data.entries.length === 0 && journalOffset === 0) {
    container.innerHTML = '<p class="muted">Aucune activité enregistrée pour l\'instant.</p>';
  }

  for (const entry of data.entries) {
    const div = document.createElement("div");
    div.style.padding = "8px 0";
    div.style.borderBottom = "1px solid var(--border)";
    const time = new Date(entry.created_at).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
    const icon = JOURNAL_ACTION_ICONS[entry.action] || "•";
    const link = journalLinkUrl(entry);
    div.innerHTML = `
      <div class="flex between">
        <span>${icon} ${escapeJournalHtml(entry.description)}</span>
        ${link ? `<a href="${link}" style="font-size:12px">Voir →</a>` : ""}
      </div>
      <div class="muted" style="font-size:12px">${time}</div>
    `;
    container.appendChild(div);
  }

  journalOffset += data.entries.length;
  document.getElementById("load-more-btn").style.display = journalOffset >= data.total ? "none" : "inline-block";
}

function escapeJournalHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

document.addEventListener("DOMContentLoaded", () => {
  loadJournal(true);
  document.getElementById("load-more-btn").addEventListener("click", () => loadJournal(false));
});
