async function captureGanttCanvas() {
  if (typeof html2canvas === "undefined") {
    showToast("Bibliothèque d'export indisponible (pas de connexion internet ?).");
    return null;
  }
  const wasListView = viewMode === "list";
  if (wasListView) { viewMode = "gantt"; render(); }
  const target = document.getElementById("gantt-container");
  const canvas = await html2canvas(target, { backgroundColor: "#ffffff", scale: 2 });
  if (wasListView) { viewMode = "list"; render(); }
  return canvas;
}

async function exportGanttImage() {
  const canvas = await captureGanttCanvas();
  if (!canvas) return;
  const link = document.createElement("a");
  link.download = `gantt_${ganttData.project.name.replace(/\s+/g, "_")}.png`;
  link.href = canvas.toDataURL("image/png");
  link.click();
}

async function exportGanttPDF() {
  const canvas = await captureGanttCanvas();
  if (!canvas) return;
  if (typeof window.jspdf === "undefined") {
    showToast("Bibliothèque PDF indisponible (pas de connexion internet ?).");
    return;
  }
  const { jsPDF } = window.jspdf;
  const orientation = canvas.width > canvas.height ? "l" : "p";
  const pdf = new jsPDF({ orientation, unit: "px", format: [canvas.width, canvas.height] });
  pdf.addImage(canvas.toDataURL("image/png"), "PNG", 0, 0, canvas.width, canvas.height);
  pdf.save(`gantt_${ganttData.project.name.replace(/\s+/g, "_")}.pdf`);
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("export-image-btn").addEventListener("click", exportGanttImage);
  document.getElementById("export-pdf-btn").addEventListener("click", exportGanttPDF);
});
