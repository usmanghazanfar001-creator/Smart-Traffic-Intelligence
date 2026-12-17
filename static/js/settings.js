"use strict";
function fill(s) {
  paramFields("#config", "cfg", s.config); paramFields("#ga-params", "ga", s.ga); paramFields("#pso-params", "pso", s.pso);
  $("#train_seeds").value = s.seeds.train.join(", "); $("#eval_seeds").value = s.seeds.eval.join(", ");
  $("#w_queue").value = s.weights.queue; $("#w_unserved").value = s.weights.unserved;
}
onSubmit("#settings-form", "Saving…", async () => {
  fill(await api("/settings", { method: "PUT", json: { config: readFields("#config"), ga: readFields("#ga-params"), pso: readFields("#pso-params"),
    seeds: { train: parseSeeds("#train_seeds"), eval: parseSeeds("#eval_seeds") }, weights: { queue: Number($("#w_queue").value), unserved: Number($("#w_unserved").value) } } }));
  notify("Settings saved.");
});
$("#reset").addEventListener("click", (e) => busy(e.target, "Restoring…", async () => { fill(await api("/settings", { method: "DELETE" })); notify("Defaults restored."); }));
busy(null, "Loading…", async () => fill(await api("/settings")));
