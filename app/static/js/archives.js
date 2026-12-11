// Page Archives : restaurer (tout organisateur) ou effacer pour de bon (administrateur seulement)
function arEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function loadArchives() {
  const box = document.getElementById("archives-list");
  let data;
  try { data = await apiFetch("/api/archives"); } catch (e) { box.textContent = "Impossible de charger les archives pour le moment."; return; }
  if (!data.items.length) {
    box.innerHTML = '<p class="muted">Rien dans les archives pour le moment. Tout est bien en place !</p>';
    return;
  }
  box.innerHTML = data.items.map(it => {
    const when = it.archived_at ? new Date(it.archived_at + "Z").toLocaleDateString("fr-BE", { day: "numeric", month: "long", year: "numeric" }) : "";
    return `
    <div class="journal-row flex between wrap">
      <div>
        <strong>${it.kind === "category" ? "📂" : "✅"} ${arEsc(it.name)}</strong>
        ${it.summary ? `<span class="muted"> · ${arEsc(it.summary)}</span>` : ""}
        <div class="muted" style="font-size:12px">Archivé par ${arEsc(it.archived_by || "quelqu'un")} le ${when}</div>
      </div>
      <div class="flex">
        <button type="button" onclick="restoreArchive(${it.id})">↩️ Restaurer</button>
        ${data.can_delete ? `<button type="button" class="link danger" onclick="deleteArchive(${it.id}, '${arEsc(it.name).replace(/'/g, "\\'")}')">Effacer pour de bon</button>` : ""}
      </div>
    </div>`;
  }).join("");
}

async function restoreArchive(id) {
  try {
    const r = await apiFetch(`/api/archives/${id}/restore`, { method: "POST" });
    showToast(`« ${r.name} » est de retour dans le planning.`);
    loadArchives();
  } catch (e) { showToast(e.message); }
}

async function deleteArchive(id, name) {
  if (!confirm(`Effacer « ${name} » pour de bon ? Cette action est définitive : il n'y aura plus aucun moyen de la récupérer.`)) return;
  try {
    await apiFetch(`/api/archives/${id}`, { method: "DELETE" });
    showToast("Effacé définitivement.");
    loadArchives();
  } catch (e) { showToast(e.message); }
}

loadArchives();
