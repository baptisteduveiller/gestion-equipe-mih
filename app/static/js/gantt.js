// ---- État global ----
let ganttData = null;
let zoom = "day";
let colorMode = "status";
let viewMode = "gantt";
let filters = { responsible: new Set(), status: "" };
let hourViewCenter = startOfDay(new Date());
// currentTaskId / creatingTaskContext / pendingConfirmAction sont définis dans task-modal.js (module partagé)

const ROW_HEIGHT = 34;
let SIDEBAR_WIDTH = parseInt(localStorage.getItem("ganttSidebarWidth") || "220");

const PX_PER_DAY = { month: 7, week: 22, day: 52 };
const PX_PER_HOUR = 34;
const HOUR_VIEW_DAYS = 3;

const STATUS_LABELS = { todo: "À faire", in_progress: "En cours", done: "Terminé", late: "En retard" };

function startOfDay(d) { const x = new Date(d); x.setHours(0, 0, 0, 0); return x; }
function parseISODate(s) { if (!s) return null; const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); }
function isoDate(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }
function addDays(d, n) { const x = new Date(d); x.setDate(x.getDate() + n); return x; }
function daysBetween(a, b) { return Math.round((startOfDay(b) - startOfDay(a)) / 86400000); }

let taskNumbering = { catNumbers: new Map(), taskNumbers: new Map() };

async function loadGanttData() {
  ganttData = await apiFetch("/api/gantt-data");
  window.TODAY_ISO = ganttData.today;
  window.CURRENT_PROJECT_ID = ganttData.project.id;
  initTaskModal(ganttData.tasks, ganttData.categories, loadGanttData);
  taskNumbering = computeTaskNumbering();
  render();
}

function taskById(id) { return ganttData.tasks.find(t => t.id === id); }

// ---- Construction des lignes affichées (catégories > tâches > sous-tâches) ----
function buildRows() {
  const rows = [];
  const tasksByParent = {};
  for (const t of ganttData.tasks) {
    const key = t.parent_task_id || ("cat:" + t.category_id);
    (tasksByParent[key] = tasksByParent[key] || []).push(t);
  }
  for (const key in tasksByParent) tasksByParent[key].sort((a, b) => a.order_index - b.order_index);

  function taskMatchesFilter(t) {
    if (filters.status) {
      if (filters.status === "late") { if (t.display_status !== "late") return false; }
      else if (t.status !== filters.status) return false;
    }
    if (filters.responsible.size > 0) {
      // Sélection multiple : la tâche correspond si elle matche AU MOINS
      // un des responsables (ou "non attribuées") cochés.
      const matchesAny = [...filters.responsible].some(value => {
        if (value === "unassigned") return t.responsibles.length === 0;
        const uid = parseInt(value.split(":")[1]);
        return t.responsibles.some(r => r.user_id === uid);
      });
      if (!matchesAny) return false;
    }
    return true;
  }

  function collectVisibleTaskIds(t) {
    // une tâche est "retenue" si elle correspond au filtre ou si une de ses sous-tâches correspond
    const children = tasksByParent[t.id] || [];
    const childMatches = children.some(c => collectVisibleTaskIds(c));
    return taskMatchesFilter(t) || childMatches;
  }

  const hasActiveFilter = !!(filters.status || filters.responsible.size > 0);

  function addTaskRow(t, depth) {
    if (hasActiveFilter && !collectVisibleTaskIds(t)) return;
    rows.push({ type: "task", item: t, depth });
    const children = tasksByParent[t.id] || [];
    if (!t.collapsed) {
      for (const c of children) addTaskRow(c, depth + 1);
    }
  }

  for (const cat of ganttData.categories.slice().sort((a, b) => a.order_index - b.order_index)) {
    const topTasks = tasksByParent["cat:" + cat.id] || [];
    if (hasActiveFilter && !topTasks.some(t => collectVisibleTaskIds(t))) continue;
    rows.push({ type: "category", item: cat, depth: 0 });
    if (!cat.collapsed) {
      for (const t of topTasks) addTaskRow(t, 1);
    }
  }
  return rows;
}

// ---- Plage temporelle & échelle ----
function computeRange() {
  if (zoom === "hour") {
    return { start: hourViewCenter, end: addDays(hourViewCenter, HOUR_VIEW_DAYS) };
  }
  let minD = parseISODate(ganttData.project.jour_j_date);
  let maxD = parseISODate(ganttData.project.jour_j_date);
  for (const t of ganttData.tasks) {
    if (t.start_date) { const d = parseISODate(t.start_date); if (d < minD) minD = d; }
    if (t.end_date) { const d = parseISODate(t.end_date); if (d > maxD) maxD = d; }
  }
  const pad = zoom === "month" ? 30 : 7;
  return { start: addDays(minD, -pad), end: addDays(maxD, pad) };
}

function pxPerDay() { return zoom === "hour" ? PX_PER_HOUR * 24 : PX_PER_DAY[zoom]; }

function dateToX(date, range) {
  if (zoom === "hour") {
    const hours = (date - range.start) / 3600000;
    return hours * PX_PER_HOUR;
  }
  return daysBetween(range.start, date) * pxPerDay();
}

function totalWidth(range) {
  if (zoom === "hour") return daysBetween(range.start, range.end) * 24 * PX_PER_HOUR;
  return daysBetween(range.start, range.end) * pxPerDay();
}

// ---- Rendu ----
function render() {
  document.querySelectorAll(".zoom-btn").forEach(b => b.classList.toggle("active", b.dataset.zoom === zoom));
  if (viewMode === "list") {
    document.getElementById("gantt-container").classList.add("hidden");
    document.getElementById("list-view").classList.remove("hidden");
    renderListView();
    return;
  }
  document.getElementById("gantt-container").classList.remove("hidden");
  document.getElementById("list-view").classList.add("hidden");
  document.getElementById("gantt-inner").style.setProperty("--sidebar-width", SIDEBAR_WIDTH + "px");

  const rows = buildRows();
  const range = computeRange();
  const width = totalWidth(range);

  renderHeader(range, width);
  renderRows(rows, range, width);
  renderVLines(range, width, rows.length);
  renderArrows(rows, range, width);
}

function renderHeader(range, width) {
  const el = document.getElementById("gantt-header-row");
  el.innerHTML = "";
  const sidebar = document.createElement("div");
  sidebar.className = "gantt-sidebar-cell header";
  sidebar.textContent = "Catégories / Tâches";
  const resizeHandle = document.createElement("div");
  resizeHandle.className = "gantt-sidebar-resize-handle";
  attachSidebarResize(resizeHandle);
  sidebar.appendChild(resizeHandle);
  el.appendChild(sidebar);

  const timeline = document.createElement("div");
  timeline.className = "gantt-header-timeline";
  timeline.style.width = width + "px";
  timeline.style.height = "40px";

  if (zoom === "month") {
    let cur = new Date(range.start.getFullYear(), range.start.getMonth(), 1);
    while (cur < range.end) {
      const next = new Date(cur.getFullYear(), cur.getMonth() + 1, 1);
      const x = Math.max(0, dateToX(cur, range));
      const w = dateToX(next, range) - x;
      timeline.appendChild(periodDiv(x, w, cur.toLocaleDateString("fr-FR", { month: "long", year: "numeric" }), false));
      cur = next;
    }
  } else if (zoom === "week") {
    let cur = addDays(range.start, -((range.start.getDay() + 6) % 7));
    while (cur < range.end) {
      const next = addDays(cur, 7);
      const x = dateToX(cur, range);
      timeline.appendChild(periodDiv(x, 7 * pxPerDay(), "Sem. " + isoWeek(cur), false));
      cur = next;
    }
  } else if (zoom === "day") {
    let cur = new Date(range.start);
    while (cur < range.end) {
      const next = addDays(cur, 1);
      const x = dateToX(cur, range);
      const weekday = cur.toLocaleDateString("fr-FR", { weekday: "long" });
      const dayMonth = cur.toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
      timeline.appendChild(periodDivTwoLine(x, pxPerDay(), weekday, dayMonth));
      cur = next;
    }
  } else if (zoom === "hour") {
    let cur = new Date(range.start);
    while (cur < range.end) {
      const next = addDays(cur, 1);
      const x = dateToX(cur, range);
      timeline.appendChild(periodDiv(x, 24 * PX_PER_HOUR, cur.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "short" }), false));
      for (let h = 0; h < 24; h++) {
        const hx = x + h * PX_PER_HOUR;
        timeline.appendChild(periodDiv(hx, PX_PER_HOUR, h + "h", true));
      }
      cur = next;
    }
  }
  el.appendChild(timeline);
}

function attachSidebarResize(handle) {
  let dragging = false, startX = 0, startWidth = 0;
  handle.addEventListener("mousedown", (e) => {
    dragging = true;
    startX = e.clientX;
    startWidth = SIDEBAR_WIDTH;
    e.preventDefault();
    e.stopPropagation();
  });
  document.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    SIDEBAR_WIDTH = Math.max(120, Math.min(500, startWidth + (e.clientX - startX)));
    document.getElementById("gantt-inner").style.setProperty("--sidebar-width", SIDEBAR_WIDTH + "px");
  });
  document.addEventListener("mouseup", () => {
    if (!dragging) return;
    dragging = false;
    localStorage.setItem("ganttSidebarWidth", String(SIDEBAR_WIDTH));
    render();
  });
}

function periodDiv(x, w, label, sub) {
  const d = document.createElement("div");
  d.className = "gantt-header-period" + (sub ? " sub" : "");
  d.style.left = x + "px";
  d.style.width = w + "px";
  d.textContent = label;
  return d;
}

// Échelle "Jour" : colonne sur deux lignes (jour de semaine complet en
// haut, numéro + mois en bas) pour rester lisible sans troncature, sans
// élargir la largeur de colonne (pxPerDay() inchangé).
function periodDivTwoLine(x, w, line1, line2) {
  const d = document.createElement("div");
  d.className = "gantt-header-period two-line";
  d.style.left = x + "px";
  d.style.width = w + "px";
  const l1 = document.createElement("div");
  l1.className = "gantt-header-period-line";
  l1.textContent = line1;
  const l2 = document.createElement("div");
  l2.className = "gantt-header-period-line";
  l2.textContent = line2;
  d.appendChild(l1);
  d.appendChild(l2);
  return d;
}

function isoWeek(d) {
  const target = new Date(d.valueOf());
  const dayNr = (d.getDay() + 6) % 7;
  target.setDate(target.getDate() - dayNr + 3);
  const firstThursday = new Date(target.getFullYear(), 0, 4);
  const diff = target - firstThursday;
  return 1 + Math.round(diff / 604800000);
}

function statusClass(t) {
  if (colorMode === "status") return "status-" + t.display_status;
  return "";
}

function responsibleColor(t) {
  if (!t.responsibles.length) return "#94a3b8";
  const id = t.responsibles[0].user_id;
  const palette = ["#F37021", "#ED1E79", "#16a34a", "#7c3aed", "#0891b2", "#d97706", "#65a30d"];
  return palette[id % palette.length];
}

function renderRows(rows, range, width) {
  const container = document.getElementById("gantt-rows");
  container.innerHTML = "";
  container.style.width = (SIDEBAR_WIDTH + width) + "px";

  rows.forEach((row, idx) => {
    const rowEl = document.createElement("div");
    rowEl.className = "gantt-row" + (row.type === "category" ? " category-row" : "");
    rowEl.dataset.rowIndex = idx;

    const sidebar = document.createElement("div");
    sidebar.className = "gantt-sidebar-cell";
    sidebar.style.paddingLeft = (8 + row.depth * 16) + "px";

    if (row.type === "category") {
      const toggle = document.createElement("span");
      toggle.className = "gantt-toggle";
      toggle.textContent = row.item.collapsed ? "▶" : "▼";
      toggle.onclick = () => toggleCategoryCollapse(row.item.id, !row.item.collapsed);
      sidebar.appendChild(toggle);
      const label = document.createElement("span");
      label.className = "gantt-row-label";
      const catNum = taskNumbering.catNumbers.get(row.item.id);
      label.textContent = (catNum ? catNum + ". " : "") + row.item.name;
      label.title = row.item.name;
      sidebar.appendChild(label);
      const addBtn = document.createElement("span");
      addBtn.className = "gantt-row-add-btn";
      addBtn.textContent = "+";
      addBtn.style.cursor = "pointer";
      addBtn.title = "Ajouter une tâche";
      addBtn.onclick = () => openNewTaskModal({ category_id: row.item.id, parent_task_id: null });
      sidebar.appendChild(addBtn);
    } else {
      const t = row.item;
      const hasChildren = ganttData.tasks.some(x => x.parent_task_id === t.id);
      const toggle = document.createElement("span");
      toggle.className = "gantt-toggle";
      toggle.textContent = hasChildren ? (t.collapsed ? "▶" : "▼") : "";
      if (hasChildren) toggle.onclick = () => toggleTaskCollapse(t.id, !t.collapsed);
      sidebar.appendChild(toggle);
      const label = document.createElement("span");
      label.className = "gantt-row-label";
      const taskNum = taskNumbering.taskNumbers.get(t.id);
      label.textContent = (taskNum ? taskNum + " " : "") + t.name;
      label.title = t.name;
      label.style.cursor = "pointer";
      label.onclick = () => openTaskModal(t.id);
      sidebar.appendChild(label);
      const addBtn = document.createElement("span");
      addBtn.className = "gantt-row-add-btn";
      addBtn.textContent = "+";
      addBtn.style.cursor = "pointer";
      addBtn.title = "Ajouter une sous-tâche";
      addBtn.onclick = () => openNewTaskModal({ category_id: t.category_id, parent_task_id: t.id });
      sidebar.appendChild(addBtn);
    }
    rowEl.appendChild(sidebar);

    const timelineCell = document.createElement("div");
    timelineCell.className = "gantt-row-timeline";
    timelineCell.style.width = width + "px";

    if (row.type === "task") {
      const t = row.item;
      if (t.start_date && t.end_date) {
        if (t.is_milestone) {
          const x = dateToX(parseISODate(t.start_date), range);
          const m = document.createElement("div");
          m.className = "gantt-milestone" + (t.is_critical ? " critical" : "");
          m.style.left = (x - 10) + "px";
          m.style.background = colorMode === "responsible" ? responsibleColor(t) : null;
          m.title = t.name + (t.is_critical ? " (chemin critique)" : "");
          m.onclick = () => openTaskModal(t.id);
          timelineCell.appendChild(m);
        } else {
          const bar = buildBar(t, range);
          timelineCell.appendChild(bar);
        }
      }
    }
    rowEl.appendChild(timelineCell);
    container.appendChild(rowEl);
  });
}

function buildBar(t, range) {
  const startD = parseISODate(t.start_date);
  const endD = parseISODate(t.end_date);
  let x, w;
  if (zoom === "hour") {
    const startDT = t.start_time ? new Date(startD.getFullYear(), startD.getMonth(), startD.getDate(), ...t.start_time.split(":").map(Number)) : startD;
    const endDT = t.end_time ? new Date(endD.getFullYear(), endD.getMonth(), endD.getDate(), ...t.end_time.split(":").map(Number)) : addDays(endD, 0);
    x = dateToX(startDT, range);
    w = Math.max(dateToX(endDT, range) - x, 6);
  } else {
    x = dateToX(startD, range);
    w = Math.max(dateToX(endD, range) - x, 4);
  }

  const bar = document.createElement("div");
  bar.className = "gantt-bar " + statusClass(t) + (t.is_critical ? " critical" : "");
  bar.style.left = x + "px";
  bar.style.width = w + "px";
  if (colorMode === "responsible") bar.style.background = responsibleColor(t);
  bar.dataset.taskId = t.id;
  if (t.is_critical) bar.title = "Sur le chemin critique : tout retard ici retarde le jour J";

  const progress = document.createElement("div");
  progress.className = "gantt-bar-progress";
  progress.style.width = t.progress_percent + "%";
  bar.appendChild(progress);

  const label = document.createElement("div");
  label.className = "gantt-bar-label";
  label.textContent = t.name;
  bar.appendChild(label);

  const leftHandle = document.createElement("div");
  leftHandle.className = "resize-handle left";
  bar.appendChild(leftHandle);
  const rightHandle = document.createElement("div");
  rightHandle.className = "resize-handle right";
  bar.appendChild(rightHandle);

  attachBarInteractions(bar, t, range);
  return bar;
}

function renderVLines(range, width, rowCount) {
  const totalHeight = rowCount * ROW_HEIGHT + 4;
  const jourJ = document.getElementById("gantt-jourj-line");
  const now = document.getElementById("gantt-now-line");
  jourJ.style.height = totalHeight + "px";
  now.style.height = totalHeight + "px";

  const jourJDate = parseISODate(ganttData.project.jour_j_date);
  const jx = dateToX(zoom === "hour" ? jourJDate : jourJDate, range);
  if (jx >= 0 && jx <= totalWidth(range)) {
    jourJ.style.left = (SIDEBAR_WIDTH + jx) + "px";
    jourJ.dataset.label = "Jour J";
    jourJ.style.display = "block";
  } else jourJ.style.display = "none";

  const nowDate = new Date();
  const finalNx = zoom === "hour" ? dateToX(nowDate, range) : dateToX(startOfDay(nowDate), range);
  if (finalNx >= 0 && finalNx <= totalWidth(range)) {
    now.style.left = (SIDEBAR_WIDTH + finalNx) + "px";
    now.dataset.label = "Maintenant";
    now.style.display = "block";
  } else now.style.display = "none";
}

function renderArrows(rows, range, width) {
  const svg = document.getElementById("gantt-arrows");
  const totalHeight = rows.length * ROW_HEIGHT + 4;
  svg.setAttribute("width", SIDEBAR_WIDTH + width);
  svg.setAttribute("height", totalHeight);
  // Le SVG est positionné en absolute top:0 dans .gantt-inner, qui inclut
  // l'en-tête (dates) au-dessus de .gantt-rows : sans ce décalage, les
  // coordonnées Y calculées par ligne (index * ROW_HEIGHT) démarraient au
  // sommet de l'en-tête au lieu du sommet des lignes, décalant toutes les
  // flèches vers le haut d'environ une ligne (bug d'ancrage rapporté).
  const headerHeight = document.getElementById("gantt-header-row").offsetHeight;
  svg.style.top = headerHeight + "px";
  svg.innerHTML = '<defs><marker id="arrowhead" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto"><polygon points="0 0, 7 3, 0 6" fill="#475569"/></marker></defs>';

  const rowIndexByTaskId = {};
  rows.forEach((r, idx) => { if (r.type === "task") rowIndexByTaskId[r.item.id] = idx; });

  for (const row of rows) {
    if (row.type !== "task") continue;
    const t = row.item;
    if (!t.end_date) continue;
    for (const dep of t.dependencies) {
      const predIdx = rowIndexByTaskId[dep.depends_on_task_id];
      const succIdx = rowIndexByTaskId[t.id];
      if (predIdx === undefined || succIdx === undefined) continue;
      const pred = taskById(dep.depends_on_task_id);
      if (!pred.end_date) continue;
      const x1 = SIDEBAR_WIDTH + dateToX(parseISODate(pred.end_date), range);
      const y1 = predIdx * ROW_HEIGHT + ROW_HEIGHT / 2;
      const x2 = SIDEBAR_WIDTH + dateToX(parseISODate(t.start_date), range);
      const y2 = succIdx * ROW_HEIGHT + ROW_HEIGHT / 2;
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      // Style "coudé" façon Microsoft Project : sort à droite de la barre
      // précédente, descend/monte au niveau de la ligne suivante, puis
      // rejoint horizontalement le début de la barre suivante.
      const standoff = 10;
      let d;
      if (x2 - standoff >= x1) {
        const midX = x2 - standoff;
        d = `M ${x1} ${y1} L ${midX} ${y1} L ${midX} ${y2} L ${x2} ${y2}`;
      } else {
        const outX = x1 + standoff;
        d = `M ${x1} ${y1} L ${outX} ${y1} L ${outX} ${y2} L ${x2} ${y2}`;
      }
      path.setAttribute("d", d);
      path.setAttribute("stroke", "#475569");
      path.setAttribute("fill", "none");
      path.setAttribute("stroke-width", "1.75");
      path.setAttribute("marker-end", "url(#arrowhead)");
      svg.appendChild(path);
    }
  }
}

function renderListView() {
  const tbody = document.getElementById("list-view-body");
  tbody.innerHTML = "";
  const rows = buildRows().filter(r => r.type === "task");
  for (const row of rows) {
    const t = row.item;
    const cat = ganttData.categories.find(c => c.id === t.category_id);
    const tr = document.createElement("tr");
    tr.style.cursor = "pointer";
    tr.onclick = () => openTaskModal(t.id);
    tr.innerHTML = `
      <td>${"—".repeat(row.depth)} ${t.name}</td>
      <td>${cat ? cat.name : ""}</td>
      <td>${t.start_date || ""}</td>
      <td>${t.end_date || ""}</td>
      <td>${t.progress_percent}%</td>
      <td><span class="badge ${t.display_status}">${STATUS_LABELS[t.display_status]}</span></td>
      <td>${t.responsibles.map(r => r.name).join(", ")}</td>
    `;
    tbody.appendChild(tr);
  }
}

// ---- Interactions : drag pour déplacer, poignées pour redimensionner ----
function attachBarInteractions(bar, task, range) {
  let dragging = false, resizing = null, startX = 0, originalLeft = 0, originalWidth = 0;

  bar.addEventListener("mousedown", (e) => {
    if (e.target.classList.contains("resize-handle")) {
      resizing = e.target.classList.contains("left") ? "left" : "right";
    } else {
      dragging = true;
    }
    startX = e.clientX;
    originalLeft = parseFloat(bar.style.left);
    originalWidth = parseFloat(bar.style.width);
    e.preventDefault();
  });

  document.addEventListener("mousemove", (e) => {
    if (!dragging && !resizing) return;
    const dx = e.clientX - startX;
    if (dragging) {
      bar.style.left = (originalLeft + dx) + "px";
    } else if (resizing === "right") {
      bar.style.width = Math.max(originalWidth + dx, 6) + "px";
    } else if (resizing === "left") {
      bar.style.left = (originalLeft + dx) + "px";
      bar.style.width = Math.max(originalWidth - dx, 6) + "px";
    }
  });

  document.addEventListener("mouseup", async (e) => {
    if (!dragging && !resizing) return;
    const dx = e.clientX - startX;
    const unit = zoom === "hour" ? PX_PER_HOUR : pxPerDay();
    const deltaUnits = Math.round(dx / unit);
    const wasDragging = dragging, wasResizing = resizing;
    dragging = false; resizing = null;
    if (deltaUnits === 0) {
      if (wasDragging && Math.abs(dx) < 4) openTaskModal(task.id);
      render();
      return;
    }
    if (wasDragging) {
      const deltaDays = zoom === "hour" ? deltaUnits / 24 : deltaUnits;
      const newStart = addDays(parseISODate(task.start_date), Math.round(deltaDays));
      await performMove(task.id, isoDate(newStart));
    } else if (wasResizing === "right") {
      const deltaDays = zoom === "hour" ? deltaUnits / 24 : deltaUnits;
      const newDuration = Math.max(task.duration_days + deltaDays, 0.5);
      await performUpdate(task.id, { duration_days: newDuration });
    } else if (wasResizing === "left") {
      const deltaDays = zoom === "hour" ? deltaUnits / 24 : deltaUnits;
      const newStart = addDays(parseISODate(task.start_date), Math.round(deltaDays));
      const newDuration = Math.max(task.duration_days - deltaDays, 0.5);
      if (task.is_independent) {
        await performUpdate(task.id, { start_date: isoDate(newStart), duration_days: newDuration });
      } else {
        showToast("Étirez le bord droit pour une tâche non indépendante.");
        render();
      }
    }
  });
}

async function performMove(taskId, newStartDateIso, confirm) {
  const url = `/api/tasks/${taskId}/move?new_start_date=${newStartDateIso}` + (confirm ? "&confirm=true" : "");
  const res = await apiFetch(url, { method: "POST" });
  if (res.requires_confirmation) {
    showDominoModal(res.diff, () => performMove(taskId, newStartDateIso, true));
  } else {
    await loadGanttData();
  }
}

async function performUpdate(taskId, fields, confirm) {
  const url = `/api/tasks/${taskId}` + (confirm ? "?confirm=true" : "");
  const res = await apiFetch(url, { method: "PATCH", body: JSON.stringify(fields) });
  if (res.requires_confirmation) {
    showDominoModal(res.diff, () => performUpdate(taskId, fields, true));
  } else {
    await loadGanttData();
  }
}

// ---- Collapse ----
async function toggleCategoryCollapse(id, collapsed) {
  await apiFetch(`/api/categories/${id}`, { method: "PATCH", body: JSON.stringify({ collapsed }) });
  await loadGanttData();
}
async function toggleTaskCollapse(id, collapsed) {
  await apiFetch(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ collapsed }) });
  await loadGanttData();
}

// ---- Toolbar ----
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".zoom-btn").forEach(btn => {
    btn.addEventListener("click", () => { zoom = btn.dataset.zoom; render(); });
  });
  document.querySelectorAll(".view-toggle-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      viewMode = btn.dataset.view;
      document.querySelectorAll(".view-toggle-btn").forEach(b => b.classList.toggle("active", b === btn));
      render();
    });
  });
  document.querySelectorAll(".color-mode-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      colorMode = btn.dataset.mode;
      document.querySelectorAll(".color-mode-btn").forEach(b => b.classList.toggle("active", b === btn));
      render();
    });
  });
  document.getElementById("add-category-btn").addEventListener("click", async () => {
    const name = prompt("Nom de la catégorie :");
    if (name) { await apiFetch("/api/categories", { method: "POST", body: JSON.stringify({ name }) }); await loadGanttData(); }
  });
  document.querySelectorAll('.pill-filter[data-filter-type="status"]').forEach(pill => {
    pill.addEventListener("click", () => {
      document.querySelectorAll('.pill-filter[data-filter-type="status"]').forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      filters.status = pill.dataset.value;
      render();
    });
  });
  document.querySelectorAll('.pill-filter[data-filter-type="responsible"]').forEach(pill => {
    pill.addEventListener("click", () => {
      const value = pill.dataset.value;
      const allPill = document.querySelector('.pill-filter[data-filter-type="responsible"][data-value=""]');
      if (value === "") {
        // "Tous" : réinitialise la sélection
        filters.responsible.clear();
        document.querySelectorAll('.pill-filter[data-filter-type="responsible"]').forEach(p => p.classList.remove("active"));
        allPill.classList.add("active");
      } else {
        if (filters.responsible.has(value)) {
          filters.responsible.delete(value);
          pill.classList.remove("active");
        } else {
          filters.responsible.add(value);
          pill.classList.add("active");
        }
        allPill.classList.toggle("active", filters.responsible.size === 0);
      }
      render();
    });
  });

  loadGanttData();
  setInterval(() => { if (ganttData && viewMode === "gantt") renderVLines(computeRange(), totalWidth(computeRange()), buildRows().length); }, 60000);
});
