"use strict";
const view = new Intersection("#intersection");
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

$("#snapshot").addEventListener("click", (e) => busy(e.target, "Simulating…", async () => {
  const r = await api("/simulate", { method: "POST", json: { name: "Overview snapshot", config: { duration: 600 } } });
  $("#snap-status").textContent = `average wait ${fmt(r.metrics.avg_wait)} s over 600 s`;
  view.load(r.timeline);
  view.play(() => 5);
}));

busy(null, "Loading dashboard…", async () => {
  const [d, s] = await Promise.all([api("/dashboard"), api("/settings")]);
  let cards = "";
  if (d.latest_data) {
    const { dataset, rows } = d.latest_data;
    const last = [...rows].reverse().find((r) => !r.imputed) || rows.at(-1);
    const synthetic = dataset.source === "synthetic";
    const total = DIRS.reduce((a, k) => a + (last[k] || 0), 0);
    const c = s.config;
    const capacityShare = c.green_budget / (c.green_budget + 2 * (c.amber + c.all_red));
    const demandRatio = (Math.max(last.north, last.south) + Math.max(last.east, last.west)) / (c.saturation_rate * 3600);
    const x = demandRatio / capacityShare;
    cards += kpi("Latest hour vehicle count", total.toFixed(0), `${synthetic ? "SYNTHETIC" : "observed"} · ${last.timestamp.slice(0, 16)}`)
      + kpi("Estimated congestion", x < 0.6 ? "Low" : x < 0.85 ? "Moderate" : "High", `critical v/c ratio ${x.toFixed(2)} for that hour`);
    const tag = $("#data-tag");
    tag.textContent = synthetic ? "Synthetic data" : "Uploaded observations";
    tag.className = "tag " + (synthetic ? "warn" : "obs");
    chart("#recent", { x: rows.map((r) => r.timestamp), series: DIRS.map((k) => ({ name: k, y: rows.map((r) => r[k] ?? 0) })), ylabel: "vehicles/hour" });
  }
  const m = d.latest_model;
  cards += kpi("Model R² (test)", m ? fmt(m.report.metrics.overall.r2, 3) : "not trained", m ? `MAE ${fmt(m.report.metrics.overall.mae)} veh/h` : "train on ML Predictions");
  cards += kpi("Stored experiments", d.counts.experiments, `${plural(d.counts.datasets, "dataset")} · ${plural(d.counts.models, "model")}`) + kpi("System status", "Online", "running locally");
  const cmp = d.latest_comparison;
  if (cmp) {
    const names = Object.keys(cmp.result.results);
    chart("#compare", { type: "bar", x: names, series: [{ name: "average wait (s), evaluation seeds", y: names.map((n) => cmp.result.results[n].eval.avg_wait) }] });
    $("#compare-note").textContent = `Experiment #${cmp.id}: ${cmp.demand_source}`;
  } else $("#compare").innerHTML = '<div class="empty"><p>No comparison yet.</p><a class="button" href="/comparison">Run a comparison</a></div>';
  $("#kpis").innerHTML = cards;
  if (m) {
    const f = await api("/predict", { method: "POST", json: { model_id: m.id, horizon: 4 } });
    chart("#forecast", { type: "bar", x: f.timestamps, series: DIRS.map((k, i) => ({ name: k, y: f.predicted.map((r) => r[i]) })), ylabel: "predicted vehicles/hour" });
  } else $("#forecast").innerHTML = '<p class="muted">No trained model. <a class="button small-btn" href="/predictions">Train one</a></p>';
});
