"""Build a standalone occupancy HTML chart from _chart_data.json."""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / "_chart_data.json"
OUT = Path(__file__).resolve().parent.parent / "occupancy-day.html"

HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>G3X Sense — ocupação do quarto · 16 ago 2026</title>
<style>
  :root {
    --bg: #111318;
    --panel: #1a1d24;
    --line: #2a2e38;
    --text: #e8eaef;
    --muted: #9aa3b2;
    --you: #3dd68c;
    --you-dim: rgba(61, 214, 140, 0.18);
    --empty: #6b7280;
    --empty-dim: rgba(107, 114, 128, 0.16);
    --det: #5b8cff;
    --det-bad: #f07178;
    --score: #f0c14b;
    --bd: #c084fc;
    --me: #22d3ee;
    --rssi: #fb923c;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 "Segoe UI", system-ui, sans-serif; }
  header { padding: 28px 32px 8px; max-width: 1280px; margin: 0 auto; }
  h1 { font-size: 22px; font-weight: 650; margin: 0 0 6px; letter-spacing: -0.02em; }
  .sub { color: var(--muted); max-width: 72ch; }
  .stats { display: flex; gap: 10px; flex-wrap: wrap; margin: 18px 0 8px; }
  .stat { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 10px 14px; min-width: 120px; }
  .stat b { display: block; font-size: 18px; font-variant-numeric: tabular-nums; }
  .stat span { color: var(--muted); font-size: 12px; }
  main { max-width: 1280px; margin: 0 auto; padding: 8px 32px 48px; }
  .panel { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px 10px; margin: 14px 0; }
  .panel h2 { margin: 0 0 4px; font-size: 15px; font-weight: 600; }
  .caption { color: var(--muted); font-size: 12px; margin-bottom: 10px; }
  canvas { display: block; width: 100%; }
  .legend { display: flex; flex-wrap: wrap; gap: 14px 18px; margin: 8px 0 4px; font-size: 12px; color: var(--muted); }
  .legend i { display: inline-block; width: 12px; height: 12px; border-radius: 2px; margin-right: 6px; vertical-align: -1px; }
  .toggles { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0 12px; }
  .toggles label { display: flex; align-items: center; gap: 6px; background: #12151b; border: 1px solid var(--line); border-radius: 999px; padding: 4px 10px; cursor: pointer; font-size: 12px; }
  .toggles input { accent-color: var(--det); }
  #tip {
    position: fixed; pointer-events: none; background: #0d0f14; border: 1px solid var(--line);
    color: var(--text); padding: 8px 10px; border-radius: 8px; font-size: 12px;
    display: none; z-index: 10; min-width: 210px; box-shadow: none;
  }
  #tip b { display: block; margin-bottom: 4px; }
  #tip .row { display: flex; justify-content: space-between; gap: 16px; color: var(--muted); }
  #tip .row strong { color: var(--text); font-weight: 600; font-variant-numeric: tabular-nums; }
  .mismatch { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .mismatch ul { margin: 8px 0 0; padding-left: 18px; color: var(--muted); }
  .mismatch li { margin: 4px 0; }
  .ok { color: var(--you); }
  .bad { color: var(--det-bad); }
  @media (max-width: 800px) {
    header, main { padding-left: 16px; padding-right: 16px; }
    .mismatch { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<header>
  <h1>Quando o quarto está ocupado — 16 ago 2026</h1>
  <p class="sub">
    Faixa de cima: o que você fez. Faixa de baixo: o que o G3X Sense decidiu.
    Os gráficos mostram as métricas CSI minuto a minuto. Passe o mouse para comparar um instante.
  </p>
  <div class="stats" id="stats"></div>
</header>
<main>
  <section class="panel">
    <h2>Ocupação ao longo do dia</h2>
    <p class="caption">Verde = alguém no quarto / em casa. Cinza = quarto vazio. A faixa do detector usa o estado com histerese (<code>room_state</code>), não o frame cru.</p>
    <div class="legend">
      <span><i style="background:var(--you)"></i>Você no quarto / em casa</span>
      <span><i style="background:var(--empty)"></i>Quarto vazio</span>
      <span><i style="background:var(--det)"></i>Detector: ocupado</span>
      <span><i style="background:var(--det-bad)"></i>Detector discorda de você</span>
      <span><i style="background:#3a3f4b"></i>Sem dados</span>
    </div>
    <canvas id="lanes" height="128"></canvas>
  </section>

  <section class="panel">
    <h2>Métricas CSI</h2>
    <p class="caption">Fundo verde/cinza = verdade sua. Linhas = sensores. Onde as linhas sobem com o quarto vazio (21:10–21:50), o modelo está invertido.</p>
    <div class="toggles" id="toggles"></div>
    <canvas id="series" height="340"></canvas>
  </section>

  <section class="mismatch">
    <div class="panel">
      <h2>Onde o gráfico ajuda</h2>
      <ul>
        <li><span class="ok">14:10–15:35 almoço:</span> anomaly ~0, presença 0%. Quarto vazio fica claro.</li>
        <li><span class="ok">17:15–20:30 dormindo:</span> RSSI estável (~−53), movimento baixo, distância ao baseline ~2. Corpo quieto, não vazio.</li>
        <li><span class="bad">21:10–21:50 fora de casa:</span> presença 100% e anomaly ~2.7 — o detector trata vazio como ocupado. O baseline já tinha “aprendido” você na cama.</li>
        <li>Presença bruta (pontos acima do limiar) é mais honesta que o estado sticky. Depois das 17h o detector fica ocupado o resto do dia.</li>
      </ul>
    </div>
    <div class="panel">
      <h2>Como ler cada linha</h2>
      <ul>
        <li><b>Anomaly score</b> — acima do limiar (~1.15–1.35) o frame vira “presença”.</li>
        <li><b>Distância ao baseline</b> — quão diferente o CSI está da sala vazia aprendida. Alto demais depois das 21h = baseline errado.</li>
        <li><b>Energia de movimento</b> — variação temporal. Sobe quando você anda; cai dormindo.</li>
        <li><b>Presença %</b> — fração dos frames do minuto acima do limiar. Melhor proxy visual do que “ocupado/vazio”.</li>
        <li><b>RSSI</b> — força do link Ligga↔ESP32. Queda forte costuma ser movimento no caminho do sinal.</li>
      </ul>
    </div>
  </section>
</main>
<div id="tip"></div>
<script>
const DATA = __DATA__;

const SERIES = [
  { key: "pres", label: "Presença bruta (%)", color: "#3dd68c", axis: "pct", on: true },
  { key: "occ",  label: "Estado detector (%)", color: "#5b8cff", axis: "pct", on: true },
  { key: "a",    label: "Anomaly score", color: "#f0c14b", axis: "score", on: true },
  { key: "bd",   label: "Distância ao baseline", color: "#c084fc", axis: "score", on: true },
  { key: "me",   label: "Energia de movimento", color: "#22d3ee", axis: "score", on: false },
  { key: "rssi", label: "RSSI (dBm, deslocado)", color: "#fb923c", axis: "rssi", on: false },
];

const minutes = DATA.minutes;
const t0 = minutes[0].ts;
const t1 = minutes[minutes.length - 1].ts;
const span = Math.max(t1 - t0, 1);

function xOf(ts, w, pad) { return pad.l + ((ts - t0) / span) * (w - pad.l - pad.r); }
function fmt(n, d=1) { return Number(n).toFixed(d); }

function agree() {
  let ok = 0, n = 0;
  for (const m of minutes) {
    const w = DATA.windows.find(x => m.ts >= x.start_ts && m.ts < x.end_ts);
    if (!w) continue;
    n++;
    const pred = m.occ >= 50;
    if (pred === w.home) ok++;
  }
  return n ? Math.round(100 * ok / n) : 0;
}

function occupiedMinutes() {
  let you = 0, det = 0, n = 0;
  for (const m of minutes) {
    const w = DATA.windows.find(x => m.ts >= x.start_ts && m.ts < x.end_ts);
    if (!w) continue;
    n++;
    if (w.home) you++;
    if (m.occ >= 50) det++;
  }
  return { youPct: Math.round(100 * you / n), detPct: Math.round(100 * det / n) };
}

function renderStats() {
  const c = DATA.coverage;
  const a = agree();
  const o = occupiedMinutes();
  const items = [
    [c.hours + " h", "cobertura"],
    [c.frames.toLocaleString("pt-BR"), "frames CSI"],
    [c.fps + " Hz", "taxa média"],
    [o.youPct + "%", "você no quarto"],
    [o.detPct + "%", "detector ocupado"],
    [a + "%", "acordo minuto a minuto"],
  ];
  document.getElementById("stats").innerHTML = items.map(([b,s]) =>
    `<div class="stat"><b>${b}</b><span>${s}</span></div>`
  ).join("");
}

function drawLanes(hoverTs) {
  const canvas = document.getElementById("lanes");
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth;
  const cssH = 128;
  canvas.width = Math.floor(cssW * dpr);
  canvas.height = Math.floor(cssH * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const pad = { l: 108, r: 16, t: 8, b: 28 };
  const h = cssH;
  ctx.clearRect(0, 0, cssW, h);

  const rowH = 28;
  const rows = [
    { y: 18, label: "Você" },
    { y: 58, label: "Detector" },
  ];

  ctx.font = "12px Segoe UI, system-ui, sans-serif";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#9aa3b2";
  ctx.fillText("Você", 12, rows[0].y + rowH / 2);
  ctx.fillText("Detector", 12, rows[1].y + rowH / 2);

  const plotW = cssW - pad.l - pad.r;
  const x0 = pad.l;
  const barW = Math.max(plotW / minutes.length, 1);

  for (const win of DATA.windows) {
    const x = x0 + ((win.start_ts - t0) / span) * plotW;
    const x2 = x0 + ((win.end_ts - t0) / span) * plotW;
    ctx.fillStyle = win.home ? "rgba(61,214,140,0.85)" : "rgba(107,114,128,0.7)";
    ctx.fillRect(x, rows[0].y, Math.max(x2 - x, 1), rowH);
  }

  for (const m of minutes) {
    const x = x0 + ((m.ts - t0) / span) * plotW;
    const occupied = m.occ >= 50;
    const win = DATA.windows.find(x => m.ts >= x.start_ts && m.ts < x.end_ts);
    const disagree = win && occupied !== win.home;
    ctx.fillStyle = disagree ? "#f07178" : occupied ? "#5b8cff" : "rgba(107,114,128,0.7)";
    ctx.fillRect(x, rows[1].y, barW + 0.5, rowH);
  }

  ctx.fillStyle = "#9aa3b2";
  ctx.font = "11px Segoe UI, system-ui, sans-serif";
  ctx.textBaseline = "top";
  const ticks = ["13:18","14:10","15:35","15:45","17:15","19:50","20:30","21:10","21:50","22:09"];
  for (const lab of ticks) {
    const m = minutes.find(x => x.t === lab) || DATA.windows.find(x => x.start === lab);
    const ts = m ? (m.ts || m.start_ts) : null;
    if (!ts) continue;
    const x = x0 + ((ts - t0) / span) * plotW;
    ctx.fillText(lab, x, h - 22);
  }

  if (hoverTs) {
    const x = x0 + ((hoverTs - t0) / span) * plotW;
    ctx.strokeStyle = "rgba(232,234,239,0.55)";
    ctx.beginPath(); ctx.moveTo(x, 10); ctx.lineTo(x, h - 26); ctx.stroke();
  }
}

function yMap(val, key, h, pad) {
  const plotH = h - pad.t - pad.b;
  if (key === "pres" || key === "occ") return pad.t + (1 - val / 100) * plotH;
  if (key === "rssi") {
    const v = (val + 70) / 25;
    return pad.t + (1 - Math.min(Math.max(v, 0), 1)) * plotH;
  }
  const max = 12;
  return pad.t + (1 - Math.min(val / max, 1)) * plotH;
}

function drawSeries(hoverTs) {
  const canvas = document.getElementById("series");
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth;
  const cssH = 340;
  canvas.width = Math.floor(cssW * dpr);
  canvas.height = Math.floor(cssH * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const pad = { l: 48, r: 16, t: 12, b: 32 };
  const w = cssW, h = cssH;
  ctx.clearRect(0, 0, w, h);

  const plotW = w - pad.l - pad.r;
  const plotH = h - pad.t - pad.b;

  for (const win of DATA.windows) {
    const x = pad.l + ((win.start_ts - t0) / span) * plotW;
    const x2 = pad.l + ((win.end_ts - t0) / span) * plotW;
    ctx.fillStyle = win.home ? "rgba(61,214,140,0.10)" : "rgba(107,114,128,0.10)";
    ctx.fillRect(x, pad.t, Math.max(x2 - x, 1), plotH);
  }

  ctx.strokeStyle = "#2a2e38";
  ctx.fillStyle = "#9aa3b2";
  ctx.font = "11px Segoe UI, system-ui, sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (const v of [0, 25, 50, 75, 100]) {
    const y = pad.t + (1 - v / 100) * plotH;
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();
    ctx.fillText(v + "%", pad.l - 8, y);
  }

  const active = SERIES.filter(s => s.on);
  for (const s of active) {
    ctx.beginPath();
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 1.6;
    let started = false;
    for (const m of minutes) {
      const x = pad.l + ((m.ts - t0) / span) * plotW;
      const y = yMap(m[s.key], s.key, h, pad);
      if (!started) { ctx.moveTo(x, y); started = true; }
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  ctx.strokeStyle = "rgba(240,193,75,0.45)";
  ctx.setLineDash([4, 4]);
  const yThr = yMap(1.35, "a", h, pad);
  ctx.beginPath(); ctx.moveTo(pad.l, yThr); ctx.lineTo(w - pad.r, yThr); ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = "#f0c14b";
  ctx.textAlign = "left";
  ctx.fillText("limiar ~1.35", pad.l + 6, yThr - 8);

  for (const ev of DATA.events) {
    if (ev.kind !== "arrival" && ev.kind !== "departure") continue;
    const x = pad.l + ((ev.ts - t0) / span) * plotW;
    ctx.strokeStyle = ev.kind === "arrival" ? "rgba(61,214,140,0.35)" : "rgba(240,113,120,0.35)";
    ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t + plotH); ctx.stroke();
  }

  ctx.fillStyle = "#9aa3b2";
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const ticks = ["13:18","14:10","15:35","17:15","19:50","21:10","21:50","22:09"];
  for (const lab of ticks) {
    const hit = minutes.find(x => x.t === lab) || DATA.windows.find(x => x.start === lab);
    const ts = hit ? (hit.ts || hit.start_ts) : null;
    if (!ts) continue;
    const x = pad.l + ((ts - t0) / span) * plotW;
    ctx.fillText(lab, x, h - 22);
  }

  if (hoverTs) {
    const x = pad.l + ((hoverTs - t0) / span) * plotW;
    ctx.strokeStyle = "rgba(232,234,239,0.7)";
    ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t + plotH); ctx.stroke();
  }
}

function nearest(ts) {
  let best = minutes[0], d = Infinity;
  for (const m of minutes) {
    const dd = Math.abs(m.ts - ts);
    if (dd < d) { d = dd; best = m; }
  }
  return best;
}

function showTip(ev, m) {
  const tip = document.getElementById("tip");
  const w = DATA.windows.find(x => m.ts >= x.start_ts && m.ts < x.end_ts);
  const you = w ? (w.home ? "no quarto / em casa" : "vazio") : "?";
  const det = m.occ >= 50 ? "ocupado" : "vazio";
  const clash = w && (w.home !== (m.occ >= 50));
  tip.style.display = "block";
  tip.style.left = Math.min(ev.clientX + 14, window.innerWidth - 240) + "px";
  tip.style.top = Math.min(ev.clientY + 14, window.innerHeight - 180) + "px";
  tip.innerHTML = `<b>${m.t}${w ? " · " + w.desc : ""}</b>
    <div class="row"><span>Você</span><strong>${you}</strong></div>
    <div class="row"><span>Detector</span><strong style="color:${clash ? "#f07178" : "#3dd68c"}">${det}${clash ? " (erra)" : ""}</strong></div>
    <div class="row"><span>Presença bruta</span><strong>${fmt(m.pres,1)}%</strong></div>
    <div class="row"><span>Anomaly</span><strong>${fmt(m.a,2)}</strong></div>
    <div class="row"><span>Baseline dist.</span><strong>${fmt(m.bd,2)}</strong></div>
    <div class="row"><span>Movimento</span><strong>${fmt(m.me,2)}</strong></div>
    <div class="row"><span>RSSI</span><strong>${fmt(m.rssi,1)} dBm</strong></div>`;
}

function hideTip() { document.getElementById("tip").style.display = "none"; }

function bindHover(id) {
  const canvas = document.getElementById(id);
  canvas.addEventListener("mousemove", (ev) => {
    const rect = canvas.getBoundingClientRect();
    const padL = id === "lanes" ? 108 : 48;
    const padR = 16;
    const x = ev.clientX - rect.left;
    const frac = (x - padL) / Math.max(rect.width - padL - padR, 1);
    const ts = t0 + Math.min(Math.max(frac, 0), 1) * span;
    const m = nearest(ts);
    drawLanes(m.ts);
    drawSeries(m.ts);
    showTip(ev, m);
  });
  canvas.addEventListener("mouseleave", () => {
    hideTip();
    drawLanes(null);
    drawSeries(null);
  });
}

function renderToggles() {
  const el = document.getElementById("toggles");
  el.innerHTML = SERIES.map((s, i) =>
    `<label><input type="checkbox" data-i="${i}" ${s.on ? "checked" : ""}><span style="color:${s.color}">${s.label}</span></label>`
  ).join("");
  el.addEventListener("change", (ev) => {
    const i = Number(ev.target.dataset.i);
    SERIES[i].on = ev.target.checked;
    drawSeries(null);
  });
}

function resize() {
  drawLanes(null);
  drawSeries(null);
}

renderStats();
renderToggles();
resize();
bindHover("lanes");
bindHover("series");
window.addEventListener("resize", resize);
</script>
</body>
</html>
"""


def main() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    html = HTML.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    OUT.write_text(html, encoding="utf-8")
    print("wrote", OUT, "bytes", OUT.stat().st_size)


if __name__ == "__main__":
    main()
