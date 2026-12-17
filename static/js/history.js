"use strict";
async function load() {
  const rows = await api("/history" + ($("#kind").value ? `?kind=${$("#kind").value}` : ""));
  table("#list", ["#", "Name", "Type", "Demand", "Created (UTC)", "Actions"], rows.map((r) => [r.id, esc(r.name), esc(r.kind), esc(r.demand_source), esc(r.created_at),
    `<button class="small-btn" data-view="${r.id}">View</button>${exportLinks(r.id)}<button class="ghost small-btn" data-delete="${r.id}">Delete</button>`]));
}
async function show(id) {
  const e = await api(`/history/${id}`);
  $("#detail").hidden = false;
  $("#detail-title").textContent = `#${e.id} ${e.name}`;
  $("#detail-source").textContent = `Simulation results · demand: ${e.demand_source}`;
  table("#detail-metrics", ["Controller", "Split", "Avg wait (s)", "Avg queue", "Max queue", "Throughput", "Arrived", "Served", "Unserved"],
    e.metrics.map((m) => [esc(m.algorithm), esc(m.split), fmt(m.avg_wait, 2), fmt(m.avg_queue, 2), fmt(m.max_queue), fmt(m.throughput_vph, 0), fmt(m.arrived), fmt(m.served), fmt(m.unserved)]));
  const shown = e.metrics.filter((m) => m.split === "evaluation" || m.split === "single seed");
  chart("#detail-chart", { type: "bar", x: shown.map((m) => m.algorithm), series: [{ name: "average wait (s)", y: shown.map((m) => m.avg_wait) }] });
  $("#detail-request").textContent = JSON.stringify(e.request, null, 2);
  $("#detail").scrollIntoView();
}
$("#kind").addEventListener("change", () => busy(null, "Loading…", load));
$("#list").addEventListener("click", (ev) => {
  const { view, delete: del } = ev.target.dataset;
  if (view) busy(ev.target, "Loading…", () => show(view));
  if (del && confirm(`Delete experiment #${del}?`)) busy(ev.target, "Deleting…", async () => { await api(`/history/${del}`, { method: "DELETE" }); $("#detail").hidden = true; await load(); });
});
busy(null, "Loading…", load);
