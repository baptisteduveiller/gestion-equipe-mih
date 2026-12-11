// Signalement bénévole : aperçu de la photo, réduction avant envoi, validation
const MAX_SIDE = 1600;

function resizeImage(file) {
  return new Promise((resolve) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const scale = Math.min(1, MAX_SIDE / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((blob) => {
        URL.revokeObjectURL(url);
        resolve(blob ? new File([blob], "photo.jpg", { type: "image/jpeg" }) : file);
      }, "image/jpeg", 0.8);
    };
    img.onerror = () => { URL.revokeObjectURL(url); resolve(file); };
    img.src = url;
  });
}

document.addEventListener("DOMContentLoaded", () => {
  const input = document.getElementById("v-photo");
  const preview = document.getElementById("v-photo-preview");
  const label = document.getElementById("v-photo-label");
  const form = document.getElementById("v-report-form");
  const errorBox = document.getElementById("v-report-error");

  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) return;
    const small = await resizeImage(file);
    try {
      const dt = new DataTransfer();
      dt.items.add(small);
      input.files = dt.files;
    } catch (e) { /* navigateur ancien : on envoie la photo d'origine */ }
    preview.src = URL.createObjectURL(small);
    preview.hidden = false;
    label.innerHTML = '<span aria-hidden="true">📸</span> Changer la photo';
    errorBox.hidden = true;
  });

  form.addEventListener("submit", (e) => {
    const hasText = document.getElementById("v-desc").value.trim().length > 0;
    if (!hasText && !input.files.length) {
      e.preventDefault();
      errorBox.hidden = false;
      return;
    }
    const btn = document.getElementById("v-report-send");
    btn.disabled = true;
    btn.innerHTML = "Envoi en cours…";
  });
});
