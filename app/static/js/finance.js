function formatMoney(v) {
  return (v || 0).toLocaleString("fr-FR", { maximumFractionDigits: 0 }) + " €";
}

async function loadFinanceSummary() {
  const summary = await apiFetch("/api/finance/summary");
  renderTotals(summary.totals);
  renderAlerts(summary.alerts);
  renderByCategory(summary.by_category);
}

function renderTotals(t) {
  const cards = [
    { label: "Coûts estimés", value: t.cost_estimated },
    { label: "Coûts réels", value: t.cost_actual },
    { label: "Revenus estimés", value: t.revenue_estimated },
    { label: "Revenus réels", value: t.revenue_actual },
    { label: "Solde estimé", value: t.balance_estimated, big: true },
    { label: "Solde réel", value: t.balance_actual, big: true },
  ];
  document.getElementById("finance-totals").innerHTML = cards.map(c => `
    <div class="card">
      <div class="muted" style="font-size:12px">${c.label}</div>
      <div style="font-size:${c.big ? 22 : 18}px;font-weight:700;color:${c.value < 0 ? "var(--danger)" : "var(--text)"}">${formatMoney(c.value)}</div>
    </div>
  `).join("");
}

function renderAlerts(alerts) {
  const el = document.getElementById("finance-alerts");
  if (!alerts.length) { el.innerHTML = ""; return; }
  el.innerHTML = alerts.map(a => `
    <div class="card mb" style="border-color:var(--warning)">
      ⚠️ <strong>${a.category}</strong> : écart de ${a.deviation_percent}% entre coût estimé (${formatMoney(a.cost_estimated)}) et coût réel (${formatMoney(a.cost_actual)})
    </div>
  `).join("");
}

function renderByCategory(rows) {
  document.getElementById("finance-by-category").innerHTML = rows.map(r => `
    <tr>
      <td>${r.category}</td>
      <td>${formatMoney(r.cost_estimated)}</td>
      <td>${formatMoney(r.cost_actual)}</td>
      <td>${formatMoney(r.revenue_estimated)}</td>
      <td>${formatMoney(r.revenue_actual)}</td>
      <td style="color:${r.balance_actual < 0 ? 'var(--danger)' : 'var(--success)'}">${formatMoney(r.balance_actual)}</td>
    </tr>
  `).join("") || '<tr><td class="muted">Aucune donnée</td></tr>';
}

async function loadBalanceCurve() {
  const data = await apiFetch("/api/finance/balance-curve");
  drawChart(data);
}

function drawChart(data) {
  const svg = document.getElementById("balance-chart");
  svg.innerHTML = "";
  const W = 900, H = 300, PAD = 40;

  const allDates = [...data.estimated.map(p => p.date), ...data.actual.map(p => p.date), data.today];
  if (allDates.length === 0) return;
  const dateNums = allDates.map(d => new Date(d).getTime());
  const minD = Math.min(...dateNums), maxD = Math.max(...dateNums);
  const allValues = [0, ...data.estimated.map(p => p.balance), ...data.actual.map(p => p.balance)];
  const minV = Math.min(...allValues), maxV = Math.max(...allValues);
  const spanV = (maxV - minV) || 1;

  function x(dateStr) {
    const t = new Date(dateStr).getTime();
    if (maxD === minD) return PAD;
    return PAD + ((t - minD) / (maxD - minD)) * (W - 2 * PAD);
  }
  function y(v) {
    return H - PAD - ((v - minV) / spanV) * (H - 2 * PAD);
  }

  const zeroY = y(0);
  svg.insertAdjacentHTML("beforeend", `<line x1="${PAD}" y1="${zeroY}" x2="${W - PAD}" y2="${zeroY}" stroke="#cbd5e1" stroke-dasharray="4"/>`);

  function pathFor(points, color) {
    if (points.length === 0) return "";
    let d = points.map((p, i) => `${i === 0 ? "M" : "L"} ${x(p.date)} ${y(p.balance)}`).join(" ");
    return `<path d="${d}" stroke="${color}" fill="none" stroke-width="2.5"/>`;
  }

  svg.insertAdjacentHTML("beforeend", pathFor(data.estimated, "#2563eb"));
  svg.insertAdjacentHTML("beforeend", pathFor(data.actual, "#16a34a"));

  const todayX = x(data.today);
  svg.insertAdjacentHTML("beforeend", `<line x1="${todayX}" y1="${PAD}" x2="${todayX}" y2="${H - PAD}" stroke="#ef4444" stroke-width="2"/>`);
  svg.insertAdjacentHTML("beforeend", `<text x="${todayX + 4}" y="${PAD}" font-size="11" fill="#ef4444">Aujourd'hui</text>`);
}

async function loadForecasts() {
  const forecasts = await apiFetch("/api/finance/forecasts");
  document.getElementById("forecasts-list").innerHTML = forecasts.map(f => `
    <tr>
      <td>${f.label}</td><td>${f.quantity}</td><td>${f.unit_price}€</td><td>${formatMoney(f.amount)}</td><td>${f.expected_date}</td>
      <td><button type="button" class="secondary" onclick="deleteForecast(${f.id})">✕</button></td>
    </tr>
  `).join("") || '<tr><td class="muted">Aucune prévision</td></tr>';
}

async function addForecast() {
  const payload = {
    label: document.getElementById("ff-label").value,
    quantity: parseFloat(document.getElementById("ff-quantity").value) || 1,
    unit_price: parseFloat(document.getElementById("ff-unit-price").value) || 0,
    expected_date: document.getElementById("ff-date").value,
  };
  if (!payload.label || !payload.expected_date) { showToast("Libellé et date requis."); return; }
  await apiFetch("/api/finance/forecasts", { method: "POST", body: JSON.stringify(payload) });
  document.getElementById("ff-label").value = "";
  await loadForecasts();
  await loadBalanceCurve();
}

async function deleteForecast(id) {
  await apiFetch(`/api/finance/forecasts/${id}`, { method: "DELETE" });
  await loadForecasts();
  await loadBalanceCurve();
}

document.addEventListener("DOMContentLoaded", () => {
  loadFinanceSummary();
  loadBalanceCurve();
  loadForecasts();
});
