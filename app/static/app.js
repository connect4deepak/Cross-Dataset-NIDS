"use strict";

// ---------- state ----------
let session = null;
let running = false;
let timer = null;
let network = "2017";
let limits = {};
let gateBatch = 1000;

const $ = (id) => document.getElementById(id);
const pct = (v, d = 1) => (v === null || v === undefined ? "–" : (v * 100).toFixed(d) + " %");
const num = (v) => Number(v).toLocaleString("en-GB");

// ---------- API ----------
async function post(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 404) { session = null; throw new Error("session expired"); }
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

async function ensureSession() {
  if (!session) session = (await post("/api/sessions")).session;
  return session;
}

async function step() {
  try {
    await ensureSession();
    const data = await post(`/api/sessions/${session}/step`, {
      network: network,
      speed: Number($("speed").value),
      attack_mode: $("attack-mode").value,
    });
    render(data);
  } catch (error) {
    console.warn(error);
  }
}

// ---------- controls ----------
function setRunning(on) {
  running = on;
  $("run").textContent = on ? "Pause" : "Start";
  if (timer) clearInterval(timer);
  timer = on ? setInterval(step, 1000) : null;
  if (on) step();
}

document.querySelectorAll("#network button").forEach((button) => {
  button.addEventListener("click", () => {
    network = button.dataset.network;
    document.querySelectorAll("#network button").forEach((b) => b.classList.toggle("active", b === button));
  });
});
$("speed").addEventListener("input", () => { $("speed-value").textContent = $("speed").value; });
$("run").addEventListener("click", () => setRunning(!running));
$("reset").addEventListener("click", async () => {
  if (!session) return;
  try { render(await post(`/api/sessions/${session}/reset`)); } catch (error) { console.warn(error); }
});

// ---------- rendering ----------
function cell(row, text, className) {
  const td = document.createElement("td");
  if (className) {
    const span = document.createElement("span");
    span.className = className;
    span.textContent = text;
    td.appendChild(span);
  } else {
    td.textContent = text;
  }
  row.appendChild(td);
}

function emptyRow(tbody, columns, text) {
  tbody.replaceChildren();
  const row = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = columns; td.className = "muted"; td.textContent = text;
  row.appendChild(td); tbody.appendChild(row);
}

function setSignal(prefix, value, limit, scaleMax) {
  const over = value > limit;
  $(prefix + "-text").textContent = (value === null ? "–" : value.toFixed(3)) + "  (limit " + limit.toFixed(3) + ")";
  const fill = $(prefix + "-fill");
  fill.style.width = (value === null ? 0 : Math.min(100, (value / scaleMax) * 100)) + "%";
  fill.classList.toggle("over", value !== null && over);
  $(prefix + "-limit").style.left = Math.min(100, (limit / scaleMax) * 100) + "%";
}

function render(data) {
  const last = data.history.length ? data.history[data.history.length - 1] : { flows: 0 };
  $("k-rate").textContent = num(last.flows);
  $("k-flows").textContent = num(data.flows);
  $("k-alerts").textContent = num(data.alerts);
  $("k-recall").textContent = pct(data.recall);
  $("k-fpr").textContent = pct(data.false_alarm_rate, 2);
  $("k-ms").textContent = data.score_ms_per_1000 ? data.score_ms_per_1000.toFixed(1) + " ms / 1k" : "–";
  $("gate-next").textContent = "· next check in " + num(Math.max(0, gateBatch - data.pending_for_gate)) + " flows";

  drawChart(data.history);
  renderGate(data.gate);
  renderFeed(data.feed);
  renderFamilies(data.families);
}

function renderGate(results) {
  const verdict = $("verdict");
  const tbody = $("gate-rows");
  if (!results.length) {
    verdict.className = "verdict waiting";
    verdict.textContent = "Waiting for the first " + num(gateBatch) + " flows";
    emptyRow(tbody, 7, "No batches yet");
    return;
  }
  const latest = results[0];
  const alarm = latest.verdict === "Alarm";
  verdict.className = "verdict " + (alarm ? "alarm" : "trusted");
  verdict.textContent = alarm ? "ALARM: harmful drift, retraining needed" : "TRUSTED: no harmful drift";
  setSignal("s1", latest.signals.benign_domain_auc, limits.benign_domain_auc, 1.0);
  setSignal("s2", latest.signals.uncertain_share, limits.uncertain_share, Math.max(0.1, limits.uncertain_share * 5));

  tbody.replaceChildren();
  for (const r of results) {
    const row = document.createElement("tr");
    cell(row, r.batch);
    cell(row, r.time);
    cell(row, pct(r.share_network_b, 0));
    cell(row, r.signals.benign_domain_auc === null ? "–" : r.signals.benign_domain_auc.toFixed(3));
    cell(row, r.signals.uncertain_share.toFixed(3));
    cell(row, r.verdict, "tag " + r.verdict.toLowerCase());
    cell(row, r.batch_macro_f1 === undefined ? "–" : r.batch_macro_f1.toFixed(3));
    tbody.appendChild(row);
  }
}

function renderFeed(feed) {
  const tbody = $("feed-rows");
  if (!feed.length) { emptyRow(tbody, 5, "No alerts yet"); return; }
  tbody.replaceChildren();
  for (const a of feed) {
    const row = document.createElement("tr");
    cell(row, a.time);
    cell(row, "#" + num(a.flow));
    cell(row, a.network === "2017" ? "A" : "B");
    cell(row, a.score.toFixed(3));
    cell(row, a.correct ? a.true_label : "Benign (false alarm)", "tag " + (a.correct ? "correct" : "false"));
    tbody.appendChild(row);
  }
}

function renderFamilies(families) {
  const box = $("families");
  box.replaceChildren();
  if (!families.length) {
    const span = document.createElement("span");
    span.className = "muted"; span.textContent = "No attacks replayed yet";
    box.appendChild(span); return;
  }
  for (const f of families) {
    const line = document.createElement("div"); line.className = "family";
    const name = document.createElement("span"); name.textContent = f.family;
    const bar = document.createElement("div"); bar.className = "bar";
    const fill = document.createElement("div"); fill.className = "fill";
    fill.style.width = (f.seen ? (f.detected / f.seen) * 100 : 0) + "%";
    bar.appendChild(fill);
    const text = document.createElement("span"); text.className = "muted";
    text.textContent = num(f.detected) + " / " + num(f.seen) + " (" + pct(f.seen ? f.detected / f.seen : null, 0) + ")";
    line.append(name, bar, text); box.appendChild(line);
  }
}

// ---------- simple canvas chart: detected and missed attacks per second ----------
function drawChart(history) {
  const canvas = $("chart");
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  canvas.width = width * ratio; canvas.height = height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.clearRect(0, 0, width, height);

  const pad = { left: 40, right: 10, top: 10, bottom: 24 };
  const points = 60;
  const detected = history.map((h) => h.alerts);
  const missed = history.map((h) => h.missed);
  const top = Math.max(10, ...detected, ...missed) * 1.15;
  const x = (i) => pad.left + (i / (points - 1)) * (width - pad.left - pad.right);
  const y = (v) => height - pad.bottom - (v / top) * (height - pad.top - pad.bottom);

  ctx.strokeStyle = "#e3e6ea"; ctx.fillStyle = "#6b7480"; ctx.font = "11px system-ui"; ctx.lineWidth = 1;
  for (let k = 0; k <= 4; k++) {
    const v = (top / 4) * k;
    ctx.beginPath(); ctx.moveTo(pad.left, y(v)); ctx.lineTo(width - pad.right, y(v)); ctx.stroke();
    ctx.fillText(Math.round(v), 4, y(v) + 4);
  }
  ctx.fillText("last 60 s", width - pad.right - 50, height - 6);

  const offset = points - history.length;
  for (const [series, colour] of [[detected, "#2f6fdf"], [missed, "#d9792b"]]) {
    ctx.strokeStyle = colour; ctx.lineWidth = 2; ctx.beginPath();
    series.forEach((v, i) => (i ? ctx.lineTo(x(i + offset), y(v)) : ctx.moveTo(x(i + offset), y(v))));
    ctx.stroke();
  }
}

// ---------- start ----------
(async function init() {
  try {
    const info = await (await fetch("/api/info")).json();
    limits = info.limits;
    gateBatch = info.gate_batch;
    $("model-badge").textContent = "model " + info.model + " v" + info.model_version;
    $("app-badge").textContent = "app " + (String(info.app_version).startsWith("v") ? "" : "v") + info.app_version;
    $("speed").max = info.max_speed;
  } catch (error) {
    console.warn(error);
  }
  drawChart([]);
})();
