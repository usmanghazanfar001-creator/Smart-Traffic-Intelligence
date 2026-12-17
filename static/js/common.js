"use strict";
const $ = (s) => document.querySelector(s);
const COLORS = ["#2f81f7", "#22d3ee", "#34d399", "#fbbf24", "#f87171", "#c4b5fd"];
const DIRS = ["north", "south", "east", "west"];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 1) => (typeof v === "number" ? v.toFixed(d) : "–");

function notify(text, isError = false) {
  const el = $("#message");
  el.textContent = text || "";
  el.className = isError ? "error" : "";
  if (text && isError) el.scrollIntoView({ block: "nearest" });
}

async function api(path, { method = "GET", json, form } = {}) {
  const headers = { "X-Requested-With": "STI" };
  if (json !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch("/api" + path, { method, headers, body: form || (json !== undefined ? JSON.stringify(json) : undefined) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `request failed (${res.status})`);
  return data;
}

/* Runs an async action with a busy state and visible errors. */
async function busy(button, label, action) {
  if (button) button.disabled = true;
  notify(label);
  try { await action(); if ($("#message").textContent === label) notify(""); }
  catch (e) { notify(e.message, true); }
  finally { if (button) button.disabled = false; }
}
function onSubmit(selector, label, action) {
  $(selector).addEventListener("submit", (e) => { e.preventDefault(); busy(e.submitter, label, action); });
}

/* table: headers plus rows of pre-escaped HTML cells */
function table(el, head, rows) {
  $(el).innerHTML = rows.length
    ? `<table><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`
    : `<p class="muted">Nothing to show yet.</p>`;
}
const kpi = (label, value, note = "") => `<div class="kpi"><span>${esc(label)}</span><b>${esc(value)}</b><small>${esc(note)}</small></div>`;

/* Charts use Plotly when installed; otherwise a small built-in SVG renderer. */
function chart(selector, { x, series, type = "line", ylabel = "", xlabel = "" }) {
  const el = $(selector);
  if (window.Plotly) {
    const traces = series.map((s, i) => ({ x: s.x || x, y: s.y, name: s.name, type: type === "bar" ? "bar" : "scatter", mode: "lines",
      line: { color: COLORS[i % 6], dash: s.dash ? "dash" : "solid" }, marker: { color: COLORS[i % 6] } }));
    window.Plotly.react(el, traces, { paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: { color: "#8ea3c4" },
      margin: { l: 55, r: 12, t: 10, b: 55 }, height: 290, showlegend: true, legend: { orientation: "h", y: 1.15 },
      xaxis: { title: { text: xlabel }, gridcolor: "#21375c" }, yaxis: { title: { text: ylabel }, gridcolor: "#21375c", rangemode: type === "bar" ? "tozero" : "normal" } },
      { responsive: true, displaylogo: false });
    return;
  }
  const W = Math.max(el.clientWidth || 600, 300), H = type === "bar" ? 282 : 260, L = 52, R = 10, T = 10, B = type === "bar" ? 56 : 34;
  const all = series.flatMap((s) => s.y).filter(Number.isFinite);
  if (!all.length) { el.innerHTML = `<p class="muted">No data.</p>`; return; }
  let lo = type === "bar" ? 0 : Math.min(...all), hi = Math.max(...all);
  if (hi === lo) hi = lo + 1;
  hi += (hi - lo) * 0.08;
  const n = Math.max(...series.map((s) => s.y.length));
  const sx = (i, len) => L + (len < 2 ? 0.5 : i / (len - 1)) * (W - L - R);
  const sy = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const text = (a, b, t, anchor = "middle") => `<text x="${a}" y="${b}" fill="#8ea3c4" font-size="11" text-anchor="${anchor}">${esc(t)}</text>`;
  let svg = "";
  for (let k = 0; k <= 4; k++) {
    const v = lo + (k / 4) * (hi - lo);
    svg += `<line x1="${L}" x2="${W - R}" y1="${sy(v)}" y2="${sy(v)}" stroke="#21375c"/>` + text(L - 6, sy(v) + 4, v.toFixed(hi - lo < 10 ? 1 : 0), "end");
  }
  const labels = x || series[0].x || [];
  const short = (v) => String(v).replace(/^\d{4}-(\d\d-\d\d) (\d\d:\d\d).*$/, "$1 $2");
  if (type === "bar") {
    const slot = (W - L - R) / n, bw = (slot * 0.75) / series.length;
    series.forEach((s, j) => s.y.forEach((v, i) => {
      svg += `<rect x="${L + i * slot + slot * 0.12 + j * bw}" y="${sy(v)}" width="${bw * 0.94}" height="${Math.max(0, sy(0) - sy(v))}" fill="${COLORS[j % 6]}"><title>${esc(s.name)} ${esc(labels[i])}: ${v.toFixed(2)}</title></rect>`;
    }));
    if (n <= 8) { // few categories: label every bar, wrapping at spaces
      labels.forEach((l, i) => short(l).split(" ").slice(0, 3).forEach((w, k) => { svg += text(L + (i + 0.5) * slot, H - 40 + k * 11, w.slice(0, Math.max(6, Math.floor(slot / 6)))); }));
    } else {
      const every = Math.ceil(n / Math.max(1, Math.floor((W - L) / 90)));
      labels.forEach((l, i) => { if (i % every === 0) svg += text(L + (i + 0.5) * slot, H - 16, short(l).slice(0, Math.max(8, Math.floor((slot * every) / 6)))); });
    }
  } else {
    series.forEach((s, j) => {
      svg += `<polyline fill="none" stroke="${COLORS[j % 6]}" stroke-width="1.8" ${s.dash ? 'stroke-dasharray="6 4"' : ""} points="${s.y.map((v, i) => `${sx(i, s.y.length)},${sy(v)}`).join(" ")}"/>`;
    });
    const ticks = Math.min(5, labels.length);
    for (let k = 0; k < ticks; k++) {
      const i = Math.round((k / Math.max(1, ticks - 1)) * (labels.length - 1));
      svg += text(sx(i, labels.length), H - 16, short(labels[i]), k === 0 ? "start" : k === ticks - 1 ? "end" : "middle");
    }
  }
  svg += text((W + L) / 2, H - 2, xlabel) + `<text transform="translate(11 ${H / 2 - 10}) rotate(-90)" fill="#8ea3c4" font-size="11" text-anchor="middle">${esc(ylabel)}</text>`;
  el.innerHTML = `<div class="legend">${series.map((s, j) => `<span><i style="background:${COLORS[j % 6]}"></i>${esc(s.name)}</span>`).join("")}</div><svg viewBox="0 0 ${W} ${H}" role="img">${svg}</svg>`;
}

/* ---- shared parameter forms ---- */
const LABELS = {
  duration: "Duration (s)", green_budget: "Green budget per cycle (s)", min_green: "Minimum green (s)", max_green: "Maximum green (s)",
  amber: "Amber (s)", all_red: "All-red (s)", saturation_rate: "Saturation rate (veh/s)", startup_lost: "Start-up lost time (s)",
  population: "Population", generations: "Generations", tournament_size: "Tournament size", crossover_rate: "Crossover rate",
  mutation_rate: "Mutation rate", mutation_sigma: "Mutation sigma (s)", elitism: "Elites", seed: "Algorithm seed",
  variable_cycle: "Variable cycle length (0 = no, 1 = yes)", particles: "Particles", iterations: "Iterations", inertia: "Inertia w", c1: "Cognitive c1", c2: "Social c2", v_max_fraction: "Max velocity (fraction)",
};
function paramFields(selector, prefix, values) {
  const el = $(selector);
  if (!el) return;
  el.innerHTML = Object.entries(values).map(([k, v]) => `<label>${esc(LABELS[k] || k)}<input type="number" step="any" id="${prefix}-${k}" data-key="${k}" value="${esc(v)}" required></label>`).join("");
}
function readFields(selector) {
  const out = {};
  document.querySelectorAll(`${selector} input[data-key]`).forEach((i) => {
    if (i.value.trim() === "") throw new Error(`${LABELS[i.dataset.key] || i.dataset.key} is required`);
    out[i.dataset.key] = Number(i.value);
  });
  return out;
}
function parseSeeds(selector) {
  const parts = $(selector).value.split(",").map((s) => s.trim()).filter(Boolean);
  if (!parts.length || parts.some((p) => !/^\d+$/.test(p))) throw new Error("seeds must be comma-separated whole numbers");
  return parts.map(Number);
}

async function demandForm(selector) {
  const [scenarios, models] = await Promise.all([api("/scenarios"), api("/models")]);
  $(selector).innerHTML = `<div class="fields">
    <label>Demand source<select id="d-mode"><option value="scenario">Synthetic scenario</option><option value="custom">Custom rates</option><option value="prediction">ML prediction</option></select></label>
    <label data-mode="scenario">Scenario<select id="d-scenario">${Object.entries(scenarios).map(([k, v]) => `<option value="${esc(k)}" ${k === "shifting_peak" ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select></label>
    <label data-mode="custom">Rates in veh/h: one interval per line as N,S,E,W<textarea id="d-rates">600,550,250,220\n250,220,600,550</textarea></label>
    <label data-mode="prediction">Model<select id="d-model">${models.map((m) => `<option value="${m.id}">#${m.id} ${esc(m.dataset_name)}</option>`).join("") || '<option value="">no model: train one first</option>'}</select></label>
    <label data-mode="prediction">Forecast intervals (hours)<input type="number" id="d-horizon" value="4" min="1" max="24"></label>
    <label data-mode="prediction">Forecast origin<select id="d-origin"><option value="backtest">Back-test (has actuals)</option><option value="future">Future</option></select></label>
  </div>`;
  const update = () => document.querySelectorAll(`${selector} [data-mode]`).forEach((l) => { l.style.display = l.dataset.mode === $("#d-mode").value ? "" : "none"; });
  $("#d-mode").addEventListener("change", update);
  if (new URLSearchParams(location.search).get("demand") === "prediction") $("#d-mode").value = "prediction";
  update();
}
function readDemand() {
  const mode = $("#d-mode").value;
  if (mode === "scenario") return { mode, scenario: $("#d-scenario").value };
  if (mode === "custom") {
    const rates = $("#d-rates").value.trim().split("\n").map((line) => line.split(",").map((v) => (v.trim() === "" ? NaN : Number(v))));
    if (rates.some((r) => r.length !== 4 || r.some((v) => !Number.isFinite(v)))) throw new Error("each line needs four numbers: N,S,E,W");
    return { mode, rates };
  }
  if (!$("#d-model").value) throw new Error("train a model on the ML Predictions page first");
  return { mode, model_id: Number($("#d-model").value), horizon: Number($("#d-horizon").value), origin: $("#d-origin").value };
}
const exportLinks = (id) => ["csv", "json", "png"].map((f) => `<a class="button ghost small-btn" href="/api/history/${id}/export?format=${f}">${f.toUpperCase()}</a>`).join("");
