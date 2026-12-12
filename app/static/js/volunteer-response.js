// Le bénévole confirme son créneau ou prévient qu'il ne peut pas (page de sa tâche).
(function () {
  const $ = (id) => document.getElementById(id);
  const labels = { confirmed: "Finalement, je ne peux pas", unavailable: "Finalement, c'est bon, je serai là" };

  function show(status) {
    window.SHIFT_STATUS = status;
    $("shift-ask").hidden = status !== "to_confirm";
    $("shift-note").hidden = true;
    $("shift-change").hidden = status === "to_confirm";
    $("shift-change-btn").textContent = labels[status] || "";
    const chip = $("shift-chip");
    chip.classList.toggle("v-chip--ok", status === "confirmed");
    chip.textContent = status === "confirmed" ? "Tu seras là ✅" : status === "unavailable" ? "Tu as prévenu que tu ne peux pas" : "Ton créneau";
  }

  async function answer(status, note) {
    try {
      await apiFetch(`/api/v/tasks/${window.TASK_ID}/response`, { method: "POST", body: JSON.stringify({ status, note }) });
      show(status);
      showToast(status === "confirmed" ? "Merci, c'est noté. À bientôt !" : "Merci de nous avoir prévenus, on s'organise.");
    } catch (e) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
  }

  $("shift-yes").onclick = () => answer("confirmed");
  $("shift-no-open").onclick = () => { $("shift-ask").hidden = true; $("shift-note").hidden = false; $("shift-note-text").focus(); };
  $("shift-no-cancel").onclick = () => show(window.SHIFT_STATUS);
  $("shift-no-send").onclick = () => answer("unavailable", $("shift-note-text").value);
  $("shift-change-btn").onclick = () => {
    if (window.SHIFT_STATUS === "confirmed") { $("shift-change").hidden = true; $("shift-note").hidden = false; $("shift-note-text").focus(); }
    else answer("confirmed");
  };
})();
