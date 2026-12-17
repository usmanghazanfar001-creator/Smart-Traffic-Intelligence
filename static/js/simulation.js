"use strict";
const view = new Intersection("#intersection");
const button = $("#play");
view.onStop = () => (button.textContent = "Play");
const speed = () => Number($("#speed").value);

button.addEventListener("click", () => {
  if (view.timer) { view.stop(); button.textContent = "Play"; }
  else { view.play(speed); button.textContent = "Pause"; }
});
$("#speed").addEventListener("change", () => { if (view.timer) view.play(speed); });
$("#scrub").addEventListener("input", (e) => view.show(Number(e.target.value)));

function parsePlan(text) {
  if (!text.trim()) return undefined;
  return text.split(",").map((p) => {
    const m = p.trim().match(/^(\d+)\s*\/\s*(\d+)$/);
    if (!m) throw new Error("custom plan format: 40/20, 30/30");
    return [Number(m[1]), Number(m[2])];
  });
}

onSubmit("#sim-form", "Running simulation…", async () => {
  const payload = { demand: readDemand(), config: readFields("#config"), seed: Number($("#seed").value), plan: parsePlan($("#plan").value) };
  if ($("#ns_green").value) payload.ns_green = Number($("#ns_green").value);
  const r = await api("/simulate", { method: "POST", json: payload });
  const m = r.metrics;
  $("#metrics").innerHTML = kpi("Average wait", fmt(m.avg_wait) + " s", "all arrived vehicles") + kpi("Average total queue", fmt(m.avg_queue) + " veh", `max on one approach ${m.max_queue}`)
    + kpi("Throughput", fmt(m.throughput_vph, 0) + " veh/h", `${m.served} of ${m.arrived} served`) + kpi("Still queued", m.unserved, "at end of run");
  table("#directions", ["Approach", "Arrived", "Served", "Remaining", "Avg wait (s)", "Max queue"],
    DIRS.map((d) => { const p = m.per_direction[d]; return [d, p.arrived, p.served, p.remaining, fmt(p.avg_wait), p.max_queue]; }));
  const step = Math.max(1, Math.floor(r.timeline.length / 400));
  const sampled = r.timeline.filter((_, i) => i % step === 0);
  chart("#queues", { x: sampled.map((f) => f.t), series: DIRS.map((d, i) => ({ name: d, y: sampled.map((f) => f.queues[i]) })), xlabel: "time (s)", ylabel: "queued vehicles" });
  const scrub = $("#scrub");
  scrub.max = r.timeline.length - 1; scrub.disabled = false; button.disabled = false;
  view.load(r.timeline, (i) => (scrub.value = i));
  view.play(speed); button.textContent = "Pause";
  notify(`Experiment #${r.id} saved. Demand: ${r.demand_source}. Plan (NS/EW): ${r.plan.map((p) => p.join("/")).join(", ")}`);
});

busy(null, "Loading…", async () => {
  const settings = await api("/settings");
  await demandForm("#demand");
  paramFields("#config", "cfg", settings.config);
  const stored = new URLSearchParams(location.search).get("plan");
  if (stored) {
    const saved = JSON.parse(sessionStorage.getItem("sti-replay") || "null");
    if (saved) {
      $("#plan").value = saved.plan.map((p) => p.join("/")).join(", ");
      $("#seed").value = saved.seed;
      paramFields("#config", "cfg", saved.config);
      $("#d-mode").value = "custom"; $("#d-mode").dispatchEvent(new Event("change"));
      $("#d-rates").value = saved.demand.map((r) => r.join(",")).join("\n");
    }
  }
});
