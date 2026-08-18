import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const ui = Object.fromEntries(
  [
    "sourceBadge", "roomState", "confidenceRing", "confidenceValue", "rssi",
    "motion", "variance", "channel", "calibrationState", "calibrationProgress",
    "calibrateButton", "accessPoints", "frameCount", "connectionDetail", "chart",
    "learningState", "learningDetail", "storedFrames", "databaseSize",
    "lastEvent", "lastEventTime", "heroCard", "eventTimeline", "eventCount",
  ].map((id) => [id, document.getElementById(id)]),
);

let frames = 0;
let socket;
let reconnectTimer;
const history = [];

const canvas = document.getElementById("scene");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.15;

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x06101a, 0.045);
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
camera.position.set(8.6, 6.5, 10.5);

const controls = new OrbitControls(camera, canvas);
controls.target.set(0, 1.2, 0);
controls.enableDamping = true;
controls.maxPolarAngle = Math.PI * 0.48;
controls.minDistance = 5;
controls.maxDistance = 18;

scene.add(new THREE.HemisphereLight(0x73baff, 0x06101a, 1.4));
const keyLight = new THREE.PointLight(0x38ddff, 15, 18);
keyLight.position.set(-4, 4, -3);
scene.add(keyLight);

const grid = new THREE.GridHelper(12, 24, 0x24526c, 0x102a3c);
grid.material.opacity = 0.5;
grid.material.transparent = true;
scene.add(grid);

const roomMaterial = new THREE.MeshBasicMaterial({
  color: 0x18344a, wireframe: true, transparent: true, opacity: 0.22,
});
const room = new THREE.Mesh(new THREE.BoxGeometry(10, 4, 7), roomMaterial);
room.position.y = 2;
scene.add(room);

function deviceMarker(position, color) {
  const group = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.CylinderGeometry(0.18, 0.22, 0.42, 16),
    new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.5 }),
  );
  group.add(body);
  const rings = [];
  for (let i = 0; i < 3; i += 1) {
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(0.35 + i * 0.24, 0.37 + i * 0.24, 48),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.2, side: THREE.DoubleSide }),
    );
    ring.rotation.x = -Math.PI / 2;
    group.add(ring);
    rings.push(ring);
  }
  group.position.copy(position);
  scene.add(group);
  return { group, rings };
}

const apMarker = deviceMarker(new THREE.Vector3(-4.4, 0.3, -2.6), 0x35d8ff);
const sensorMarker = deviceMarker(new THREE.Vector3(4.4, 0.3, 2.6), 0x3df2a0);

const linkGeometry = new THREE.BufferGeometry().setFromPoints([
  apMarker.group.position,
  sensorMarker.group.position,
]);
const link = new THREE.Line(
  linkGeometry,
  new THREE.LineDashedMaterial({ color: 0x35d8ff, transparent: true, opacity: 0.24, dashSize: 0.25, gapSize: 0.14 }),
);
link.computeLineDistances();
scene.add(link);

const blobGroup = new THREE.Group();
const blob = new THREE.Mesh(
  new THREE.IcosahedronGeometry(1, 4),
  new THREE.MeshPhysicalMaterial({
    color: 0x35d8ff,
    emissive: 0x086b88,
    emissiveIntensity: 1.2,
    transparent: true,
    opacity: 0.05,
    roughness: 0.25,
    transmission: 0.25,
    wireframe: false,
  }),
);
blob.scale.set(0.5, 1.2, 0.5);
blobGroup.add(blob);

const pointsGeometry = new THREE.BufferGeometry();
const pointCount = 500;
const positions = new Float32Array(pointCount * 3);
for (let i = 0; i < pointCount; i += 1) {
  const radius = Math.cbrt(Math.random());
  const theta = Math.random() * Math.PI * 2;
  const phi = Math.acos(2 * Math.random() - 1);
  positions[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
  positions[i * 3 + 1] = radius * Math.cos(phi);
  positions[i * 3 + 2] = radius * Math.sin(phi) * Math.sin(theta);
}
pointsGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
const particles = new THREE.Points(
  pointsGeometry,
  new THREE.PointsMaterial({ color: 0x7de9ff, size: 0.035, transparent: true, opacity: 0 }),
);
blobGroup.add(particles);
blobGroup.position.y = 1.35;
scene.add(blobGroup);

let targetConfidence = 0;
let motionScore = 0;
let targetCenter = new THREE.Vector3(0, 1.35, 0);

function resize() {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (canvas.width !== width || canvas.height !== height) {
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  }
}

function animate(now = 0) {
  resize();
  controls.update();
  const t = now * 0.001;
  apMarker.rings.forEach((ring, index) => {
    const pulse = (t * 0.5 + index / 3) % 1;
    ring.scale.setScalar(0.7 + pulse * 0.9);
    ring.material.opacity = (1 - pulse) * 0.2;
  });
  const currentOpacity = THREE.MathUtils.lerp(blob.material.opacity, 0.06 + targetConfidence * 0.62, 0.06);
  blob.material.opacity = currentOpacity;
  particles.material.opacity = THREE.MathUtils.lerp(particles.material.opacity, targetConfidence * 0.7, 0.06);
  const pulse = 1 + Math.sin(t * (2 + motionScore * 5)) * (0.025 + motionScore * 0.08);
  const size = 0.35 + targetConfidence * 1.05;
  blobGroup.scale.set(size * pulse, (0.75 + targetConfidence * 1.1) * pulse, size * pulse);
  blobGroup.position.lerp(targetCenter, 0.035);
  blobGroup.rotation.y += 0.002 + motionScore * 0.01;
  renderer.render(scene, camera);
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);

function setSource(source, connected = true) {
  ui.sourceBadge.className = "badge";
  if (!connected) {
    ui.sourceBadge.classList.add("disconnected");
    ui.sourceBadge.innerHTML = "<span></span> DESCONECTADO";
  } else if (source === "simulated") {
    ui.sourceBadge.classList.add("simulated");
    ui.sourceBadge.innerHTML = "<span></span> SIMULADO";
  } else {
    ui.sourceBadge.classList.add("live");
    ui.sourceBadge.innerHTML = "<span></span> LIVE · ESP32";
  }
}

function formatNumber(value, digits = 2) {
  return Number.isFinite(value) ? value.toFixed(digits) : "—";
}

function updateAccessPoints(observations = {}) {
  const rows = [];
  for (const [ssid, aps] of Object.entries(observations)) {
    for (const ap of aps) {
      rows.push(`<div class="ap-row"><b>${ssid || "(oculto)"}</b><em>${ap.signal_percent ?? "—"}%</em><span>${ap.bssid} · ch ${ap.channel ?? "—"} · ${ap.band ?? ""}</span></div>`);
    }
  }
  ui.accessPoints.innerHTML = rows.length ? rows.join("") : '<p class="empty-state">Nenhum ponto de acesso encontrado no scan atual.</p>';
}

function drawChart() {
  const ctx = ui.chart.getContext("2d");
  const width = ui.chart.clientWidth * devicePixelRatio;
  const height = ui.chart.clientHeight * devicePixelRatio;
  ui.chart.width = width;
  ui.chart.height = height;
  ctx.clearRect(0, 0, width, height);
  ctx.strokeStyle = "rgba(53,216,255,.15)";
  ctx.beginPath();
  for (let i = 0; i < 4; i += 1) {
    const y = (height / 3) * i;
    ctx.moveTo(0, y); ctx.lineTo(width, y);
  }
  ctx.stroke();
  if (history.length < 2) return;
  ctx.strokeStyle = "#35d8ff";
  ctx.lineWidth = 1.5 * devicePixelRatio;
  ctx.beginPath();
  history.forEach((value, index) => {
    const x = (index / 119) * width;
    const y = height - Math.min(1, value) * height;
    if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
}

function update(data) {
  frames += 1;
  setSource(data.source, true);
  const c = data.classification;
  const f = data.features;
  targetConfidence = c.confidence;
  motionScore = Math.min(1, c.motion_score / 3);
  const center = data.signal_field?.center ?? [0.5, 0.5];
  targetCenter.set((center[0] - 0.5) * 6, 1.35, (center[1] - 0.5) * 4);

  const roomState = data.room_state;
  const calibration = data.calibration || {};
  const motionLevel = roomState === "empty"
    ? "absent"
    : roomState === "occupied"
      ? ((c.motion_level === "active" || c.state === "active")
          ? "active"
          : "present_still")
      : (c.motion_level || c.state || "absent");
  const stateLabels = {
    idle: "AMBIENTE LIVRE",
    absent: "AMBIENTE LIVRE",
    calibrating: "CALIBRANDO",
    presence: "PRESENÇA",
    present_still: "PRESENÇA",
    moving: "MOVIMENTO",
    active: "MOVIMENTO",
  };
  ui.roomState.textContent = stateLabels[motionLevel] ?? String(motionLevel).toUpperCase();
  ui.roomState.style.color = motionLevel === "active" || motionLevel === "moving"
    ? "#ffbd4a"
    : c.presence ? "#35d8ff" : "#7f98ad";

  ui.heroCard.classList.remove("state-empty", "state-occupied", "state-motion", "state-calibrating");
  if (calibration.active) {
    ui.heroCard.classList.add("state-calibrating");
  } else if (motionLevel === "active" || motionLevel === "moving") {
    ui.heroCard.classList.add("state-motion");
  } else if (roomState === "occupied" || c.presence) {
    ui.heroCard.classList.add("state-occupied");
  } else {
    ui.heroCard.classList.add("state-empty");
  }
  ui.confidenceValue.textContent = `${Math.round(c.confidence * 100)}%`;
  ui.confidenceRing.style.setProperty("--confidence", `${c.confidence * 360}deg`);
  ui.rssi.textContent = formatNumber(f.rssi ?? f.mean_rssi, 0);
  ui.motion.textContent = formatNumber(f.motion_energy ?? f.motion_band_power, 2);
  ui.variance.textContent = formatNumber(f.temporal_variance ?? f.variance, 2);
  ui.channel.textContent = data.channel || "—";
  ui.frameCount.textContent = `${frames} frames`;

  const remainingSeconds = Math.max(
    0,
    Number(calibration.duration_seconds || 0) - Number(calibration.elapsed_seconds || 0),
  );
  ui.calibrationState.textContent = calibration.active
    ? `em andamento · ${Math.ceil(remainingSeconds / 60)} min restantes`
    : calibration.calibrated ? "pronto" : "não calibrado";
  ui.calibrationProgress.style.width = `${Math.round((calibration.progress || 0) * 100)}%`;
  ui.calibrateButton.disabled = !!calibration.active;

  const learning = data.learning || {};
  ui.learningState.textContent = learning.threshold_tuning
    ? "ajustando limiar"
    : learning.learning_active ? "aprendendo vazio" : "observando";
  ui.learningDetail.textContent = learning.threshold_tuning
    ? `Ruído vazio por mais ${Math.ceil((learning.threshold_tuning_remaining_seconds || 0) / 60)} min · ${learning.threshold_training_samples || 0} amostras`
    : learning.learning_active
      ? `Baseline adaptando lentamente · limiar ${formatNumber(learning.presence_threshold, 2)}`
      : `Adaptação após 5 min vazios · quieto há ${Math.round(learning.quiet_seconds || 0)} s · limiar ${formatNumber(learning.presence_threshold, 2)}`;
  if (data.last_event) {
    ui.lastEvent.textContent = data.last_event.kind === "arrival" ? "CHEGADA" : "SAÍDA";
    ui.lastEventTime.textContent = new Date(data.last_event.recorded_at * 1000).toLocaleString();
  }
  updateAccessPoints(data.rssi_observations);
  history.push(c.confidence);
  if (history.length > 120) history.shift();
  drawChart();
  ui.connectionDetail.textContent = `${data.source} · ${data.type || "sensing"} · seq ${data.sequence} · ${new Date(data.timestamp * 1000).toLocaleTimeString()}`;
}

async function refreshEvents() {
  try {
    const response = await fetch("/api/events?limit=5");
    if (!response.ok) return;
    const payload = await response.json();
    const events = payload.events || [];
    ui.eventCount.textContent = String(events.length);
    if (!events.length) {
      ui.eventTimeline.innerHTML = '<p class="empty-state">Nenhum evento registrado ainda.</p>';
      return;
    }
    ui.eventTimeline.innerHTML = events.map((event) => {
      const kind = event.kind === "arrival" ? "arrival" : "departure";
      const label = event.kind === "arrival" ? "CHEGADA" : "SAÍDA";
      const when = new Date(event.recorded_at * 1000).toLocaleTimeString();
      return `<div class="event-row"><span class="kind ${kind}">${label}</span><time>${when}</time></div>`;
    }).join("");
  } catch (_) {
    // Timeline is secondary to live WebSocket updates.
  }
}

async function refreshStorage() {
  try {
    const response = await fetch("/api/history/summary?hours=24");
    if (!response.ok) return;
    const summary = await response.json();
    ui.storedFrames.textContent = Number(summary.frames || 0).toLocaleString("pt-BR");
    const megabytes = Number(summary.database_bytes || 0) / (1024 * 1024);
    ui.databaseSize.textContent = `${megabytes.toFixed(2)} MB · últimas 24 h`;
  } catch (_) {
    // Live WebSocket remains authoritative; storage telemetry is secondary.
  }
}

function connect() {
  clearTimeout(reconnectTimer);
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  // Prefer RuView-compatible path; fall back to /ws.
  socket = new WebSocket(`${protocol}://${location.host}/ws/sensing`);
  socket.addEventListener("open", () => {
    ui.connectionDetail.textContent = "Backend conectado; aguardando frames...";
    socket.send("hello");
  });
  socket.addEventListener("message", (event) => {
    try { update(JSON.parse(event.data)); } catch (error) { console.error(error); }
  });
  socket.addEventListener("close", () => {
    if (!socket.__triedRoot) {
      socket.__triedRoot = true;
      socket = new WebSocket(`${protocol}://${location.host}/ws`);
      socket.addEventListener("open", () => socket.send("hello"));
      socket.addEventListener("message", (event) => {
        try { update(JSON.parse(event.data)); } catch (error) { console.error(error); }
      });
      socket.addEventListener("close", () => {
        setSource("", false);
        ui.connectionDetail.textContent = "Conexão perdida; reconectando...";
        reconnectTimer = setTimeout(connect, 1800);
      });
      socket.addEventListener("error", () => socket.close());
      return;
    }
    setSource("", false);
    ui.connectionDetail.textContent = "Conexão perdida; reconectando...";
    reconnectTimer = setTimeout(connect, 1800);
  });
  socket.addEventListener("error", () => socket.close());
}

ui.calibrateButton.addEventListener("click", async () => {
  ui.calibrateButton.disabled = true;
  try {
    await fetch("/api/calibrate", { method: "POST" });
  } finally {
    setTimeout(() => { ui.calibrateButton.disabled = false; }, 1500);
  }
});

connect();
refreshStorage();
refreshEvents();
setInterval(refreshStorage, 15000);
setInterval(refreshEvents, 15000);
