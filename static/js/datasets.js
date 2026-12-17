"use strict";
const badge = (s) => `<span class="tag ${s === "synthetic" ? "warn" : "obs"}">${s === "synthetic" ? "synthetic" : "observed (uploaded)"}</span>`;
async function load() {
  const rows = await api("/datasets");
  table("#list", ["#", "Name", "Source", "Hours", "Imputed", "Period", "Actions"], rows.map((d) => [d.id, esc(d.name), badge(d.source), d.rows, d.report.imputed_rows,
    esc(`${d.report.start.slice(0, 10)} → ${d.report.end.slice(0, 10)}`), `<button class="small-btn" data-view="${d.id}">Preview</button><button class="ghost small-btn" data-delete="${d.id}">Delete</button>`]));
}
async function show(id) {
  const p = await api(`/datasets/${id}`);
  $("#preview").hidden = false;
  $("#preview-title").textContent = `Last week of dataset #${p.dataset.id} (${p.dataset.source})`;
  table("#report", ["Validation item", "Value"], Object.entries(p.dataset.report).map(([k, v]) => [esc(k.replaceAll("_", " ")), esc(v)]));
  chart("#preview-chart", { x: p.rows.map((r) => r.timestamp), series: DIRS.map((d) => ({ name: d, y: p.rows.map((r) => r[d] ?? 0) })), ylabel: "vehicles/hour" });
  $("#preview").scrollIntoView();
}
onSubmit("#upload-form", "Validating upload…", async () => {
  const form = new FormData(); form.append("file", $("#file").files[0]);
  const d = await api("/datasets/upload", { method: "POST", form });
  await load(); await show(d.id); notify(`Dataset #${d.id} accepted.`);
});
onSubmit("#generate-form", "Generating synthetic data…", async () => {
  const d = await api("/datasets/generate", { method: "POST", json: { days: Number($("#days").value), seed: Number($("#gseed").value) } });
  await load(); notify(`Synthetic dataset #${d.id} created.`);
});
$("#list").addEventListener("click", (ev) => {
  const { view, delete: del } = ev.target.dataset;
  if (view) busy(ev.target, "Loading…", () => show(view));
  if (del && confirm(`Delete dataset #${del} and its trained models?`)) busy(ev.target, "Deleting…", async () => { await api(`/datasets/${del}`, { method: "DELETE" }); $("#preview").hidden = true; await load(); });
});
busy(null, "Loading…", load);
