"use strict";
const algorithms = $("#opt-form").dataset.algorithms.split(",");
const endpoint = algorithms.length > 1 ? "/compare" : `/optimize/${algorithms[0]}`;
let last;

function planText(plan, c) { return plan.map((p) => `${p.join(" / ")} (cycle ${p[0] + p[1] + 2 * (c.amber + c.all_red)})`); }

function render(r) {
  $("#results").hidden = false;
  const names = Object.keys(r.results), res = names.map((n) => r.results[n]);
  $("#source").textContent = `Experiment #${r.id} · ${r.demand_source} · searched on seeds ${r.train_seeds.join(", ")} · evaluated on seeds ${r.eval_seeds.join(", ")}`;
  table("#summary", ["Controller", "Avg wait (s)", "Wait vs fixed", `Wait vs ${r.reference}`, "Seeds beating it", "Avg queue", "Max queue", "Throughput (veh/h)", "Unserved", "Train fitness", "Evaluations", "Runtime (s)"],
    names.map((n, i) => { const e = res[i].eval, ref = n === r.reference;
      const change = (p) => `${p > 0 ? "−" : p < 0 ? "+" : ""}${fmt(Math.abs(p))}%`;
      return [esc(n), fmt(e.avg_wait, 2), n === "Fixed-Time" ? "baseline" : change(res[i].wait_improvement_pct), ref ? "reference" : change(res[i].vs_webster_pct),
        ref ? "–" : `${res[i].seeds_better_than_webster}/${r.eval_seeds.length}`, fmt(e.avg_queue, 2), fmt(e.max_queue), fmt(e.throughput_vph, 0), fmt(e.unserved), fmt(res[i].train.fitness, 2),
        r.searches[n]?.evaluations ?? "–", r.searches[n] ? fmt(res[i].runtime_s, 2) : "–"]; }));
  const found = Object.entries(r.searches);
  for (const [sel, key] of [["#convergence", "best"], ["#mean", "mean"]])
    chart(sel, { x: found[0][1].history.map((h) => h.evaluations), series: found.map(([n, s]) => ({ name: n, y: s.history.map((h) => h[key]) })), xlabel: "fitness evaluations", ylabel: "fitness (lower is better)" });
  chart("#wait", { type: "bar", x: names, series: [{ name: "average wait", y: res.map((x) => x.eval.avg_wait) }] });
  chart("#throughput", { type: "bar", x: names, series: [{ name: "throughput", y: res.map((x) => x.eval.throughput_vph) }] });
  table("#plans", ["Interval", "Demand N,S,E,W (veh/h)", ...names], r.demand.map((d, k) => [k + 1, d.map((v) => Math.round(v)).join(", "), ...res.map((x) => planText(x.plan, r.config)[k])]));
  table("#per-seed", ["Seed", ...names], r.eval_seeds.map((s, i) => [s, ...res.map((x) => fmt(x.eval.per_seed[i].avg_wait, 2))]));
  $("#realized-card").hidden = !r.realized;
  if (r.realized) table("#realized", ["Controller", "Avg wait (s)", "Avg queue", "Throughput (veh/h)", "Unserved"],
    names.map((n) => { const e = r.realized[n]; return [esc(n), fmt(e.avg_wait, 2), fmt(e.avg_queue, 2), fmt(e.throughput_vph, 0), fmt(e.unserved)]; }));
  $("#exports").innerHTML = `Export: ${exportLinks(r.id)}` + names.map((n) => `<button type="button" class="ghost small-btn" data-replay="${esc(n)}">Replay ${esc(n)}</button>`).join("");
}

$("#exports").addEventListener("click", (e) => {
  const n = e.target.dataset?.replay;
  if (!n) return;
  sessionStorage.setItem("sti-replay", JSON.stringify({ plan: last.results[n].plan, demand: last.demand, config: last.config, seed: last.eval_seeds[0] }));
  location.href = "/simulation?plan=1";
});

onSubmit("#opt-form", "Optimising: every candidate plan is being simulated. This can take a while…", async () => {
  const payload = { name: $("#name").value || undefined, demand: readDemand(), config: readFields("#config"), train_seeds: parseSeeds("#train_seeds"), eval_seeds: parseSeeds("#eval_seeds"),
    weights: { queue: Number($("#w_queue").value), unserved: Number($("#w_unserved").value) } };
  algorithms.forEach((a) => (payload[a] = readFields(`#${a}-params`)));
  last = await api(endpoint, { method: "POST", json: payload });
  render(last);
  notify(`Finished. Saved as experiment #${last.id}.`);
});

busy(null, "Loading…", async () => {
  const s = await api("/settings");
  await demandForm("#demand");
  paramFields("#config", "cfg", s.config);
  algorithms.forEach((a) => paramFields(`#${a}-params`, a, s[a]));
  $("#train_seeds").value = s.seeds.train.join(", "); $("#eval_seeds").value = s.seeds.eval.join(", ");
  $("#w_queue").value = s.weights.queue; $("#w_unserved").value = s.weights.unserved;
});
