// =========================================================
// State
// =========================================================
let sessionDrowsy      = 0;
let sessionInattentive = 0;
let lastAlertState     = false;
let alertSoundEnabled  = true;

const alertSound = document.getElementById("alertSound");

// 🔥 IMPORTANT: backend base URL
const BASE_URL = "http://127.0.0.1:5000";

// =========================================================
// Status polling — every 1 second
// =========================================================

async function pollStatus() {
  try {
    const res  = await fetch(`${BASE_URL}/status`);
    const data = await res.json();
    updateStatus(data);
  } catch (err) {
    setStatus("no_face", "Disconnected");
  }
}

function updateStatus(data) {
  const { status, alert, ear, mar, yaw, attention_score } = data;

  setStatus(status, formatStatus(status));

  document.getElementById("earVal").textContent   = ear.toFixed(3);
  document.getElementById("marVal").textContent   = mar.toFixed(3);
  document.getElementById("yawVal").textContent   = yaw >= 0 ? `+${yaw.toFixed(3)}` : yaw.toFixed(3);
  document.getElementById("scoreVal").textContent = attention_score;

  updateScoreRing(attention_score);

  if (alert && !lastAlertState) {
    showAlert(status);
    if (alertSoundEnabled) playAlertSound();

    if (status === "drowsy")      sessionDrowsy++;
    if (status === "inattentive") sessionInattentive++;

    document.getElementById("drowsyCount").textContent      = sessionDrowsy;
    document.getElementById("inattentiveCount").textContent = sessionInattentive;
  }

  if (!alert) hideAlert();
  lastAlertState = alert;
}

// =========================================================
// Status helpers
// =========================================================

function formatStatus(status) {
  return {
    focused:     "Focused",
    drowsy:      "Drowsy — Wake Up!",
    inattentive: "Inattentive",
    no_face:     "No Face Detected",
  }[status] ?? status;
}

function setStatus(status, label) {
  const badge = document.getElementById("statusBadge");
  const text  = document.getElementById("statusText");

  badge.className = `status-badge status-${status}`;
  text.textContent = label;
}

// =========================================================
// Score ring
// =========================================================

function updateScoreRing(score) {
  const arc       = document.getElementById("scoreArc");
  const scoreText = document.getElementById("scoreText");
  const circumference = 283;

  const offset = circumference - (score / 100) * circumference;
  arc.style.strokeDashoffset = offset;
  scoreText.textContent      = score;

  if      (score >= 70) arc.style.stroke = "#22c55e";
  else if (score >= 40) arc.style.stroke = "#f59e0b";
  else                  arc.style.stroke = "#ef4444";
}

// =========================================================
// Alert
// =========================================================

function showAlert(status) {
  const banner    = document.getElementById("alertBanner");
  const alertText = document.getElementById("alertText");

  alertText.textContent = status === "drowsy"
    ? "Drowsiness detected! Please take a break."
    : "You appear to be looking away. Stay focused!";

  banner.classList.add("visible");
}

function hideAlert() {
  document.getElementById("alertBanner").classList.remove("visible");
}

async function dismissAlert() {
  hideAlert();
  lastAlertState = false;
  try {
    await fetch(`${BASE_URL}/reset`, { method: "POST" });
  } catch (_) {}
}

// =========================================================
// Logs
// =========================================================

async function refreshLogs() {
  try {
    const res  = await fetch(`${BASE_URL}/logs`);
    const logs = await res.json();
    renderLogTable(logs.slice(0, 20));
  } catch (_) {}
}

function renderLogTable(logs) {
  const tbody = document.getElementById("logBody");

  if (!logs.length) {
    tbody.innerHTML = `<tr><td colspan="4">No events yet.</td></tr>`;
    return;
  }

  tbody.innerHTML = logs.map(row => `
    <tr>
 <td style="color:var(--text-muted)">${row.id}</td>
      <td>${new Date(row.timestamp.replace('T', ' ')).toLocaleString([], {
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit'
      })}</td>
      <td>${row.status}</td>
      <td>${row.ear_value ?? "-"}</td>
      <td>${row.attention_score ?? "-"}</td>
    </tr>
  `).join("");
}

// =========================================================
// Init
// =========================================================

pollStatus();
refreshLogs();

setInterval(pollStatus, 1000);
setInterval(refreshLogs, 5000);