"use strict";
let models = [];

function showModel() {
  const m = models.find((x) => x.id === Number($("#model").value));
  if (!m) return;
  const r = m.report;
  $("#model-info").textContent = `Model #${m.id} on ${m.dataset_name} (${m.data_source}). ${r.train_rows} training rows up to ${r.train_end}; ${r.test_rows} test rows from ${r.test_start}.`;
  const row = (name, a, b) => [name, fmt(a.mae, 2), fmt(a.rmse, 2), fmt(a.r2, 3), fmt(b.mae, 2), fmt(b.rmse, 2), fmt(b.r2, 3)];
  table("#metrics", ["Approach", "RF MAE", "RF RMSE", "RF R²", "Weekly-naive MAE", "Naive RMSE", "Naive R²"],
    [row("overall", r.metrics.overall, r.naive_weekly_metrics.overall), ...DIRS.map((d) => row(d, r.metrics.per_direction[d], r.naive_weekly_metrics.per_direction[d]))]);
  const d = $("#direction").value, t = r.test_sample;
  chart("#fit", { x: t.timestamps, series: [{ name: "actual (dataset)", y: t.actual[d] }, { name: "predicted", y: t.predicted[d], dash: true }], ylabel: "vehicles/hour" });
  chart("#importance", { type: "bar", x: r.importance.map((i) => i.feature), series: [{ name: "importance", y: r.importance.map((i) => i.value) }] });
}

async function refresh(selected) {
  const [datasets, list] = await Promise.all([api("/datasets"), api("/models")]);
  models = list;
  $("#dataset").innerHTML = datasets.map((d) => `<option value="${d.id}">#${d.id} ${esc(d.name)} (${esc(d.source)})</option>`).join("");
  $("#model").innerHTML = models.map((m) => `<option value="${m.id}">#${m.id} ${esc(m.dataset_name)}</option>`).join("");
  if (selected) $("#model").value = selected;
  showModel();
}

$("#model").addEventListener("change", showModel);
$("#direction").addEventListener("change", showModel);

onSubmit("#train-form", "Training Random Forest…", async () => {
  const params = {};
  ["n_estimators", "max_depth", "min_samples_leaf", "test_fraction"].forEach((k) => (params[k] = Number($("#" + k).value)));
  params.seed = Number($("#rf_seed").value);
  const m = await api("/models/train", { method: "POST", json: { dataset_id: Number($("#dataset").value), params } });
  await refresh(m.id);
  notify(`Model #${m.id} trained. Test MAE ${fmt(m.report.metrics.overall.mae, 2)}, R² ${fmt(m.report.metrics.overall.r2, 3)}.`);
});

onSubmit("#predict-form", "Forecasting…", async () => {
  if (!$("#model").value) throw new Error("train a model first");
  const f = await api("/predict", { method: "POST", json: { model_id: Number($("#model").value), horizon: Number($("#horizon").value), origin: $("#origin").value, start_time: $("#start_time").value || null } });
  const series = DIRS.map((d, i) => ({ name: `${d} predicted`, y: f.predicted.map((r) => r[i]) }));
  if (f.actual) DIRS.forEach((d, i) => series.push({ name: `${d} actual`, y: f.actual.map((r) => r[i]) }));
  chart("#forecast", { type: "bar", x: f.timestamps, series, ylabel: "vehicles/hour" });
  table("#forecast-table", ["Hour", ...DIRS.map((d) => d + " pred."), ...(f.actual ? DIRS.map((d) => d + " actual") : [])],
    f.timestamps.map((t, h) => [esc(t.slice(0, 16)), ...f.predicted[h].map((v) => fmt(v)), ...(f.actual ? f.actual[h].map((v) => fmt(v, 0)) : [])]));
});

busy(null, "Loading…", () => refresh());
