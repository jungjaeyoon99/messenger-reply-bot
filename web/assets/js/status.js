import { Api } from "./api.js";
import { APP_CONFIG } from "./config.js";
import { el, fmtAge, fmtTime } from "./ui.js";

const $ = id => document.getElementById(id);
let timer = null;

const CLASS = {
  healthy: "healthy",
  slow: "slow",
  bad: "bad",
  "no connection": "no-connection",
};

const LABEL = {
  healthy: "Healthy",
  slow: "Slow",
  bad: "Bad",
  "no connection": "No Connection",
};

function setPill(status) {
  const pill = $("server-pill");
  pill.className = `status-pill ${CLASS[status] || "unknown"}`;
  pill.textContent = LABEL[status] || status || "확인 전";
}

function render(data) {
  setPill(data.status);
  $("server-reason").textContent = data.reason || "";
  const grid = $("server-grid");
  const device = data.device || {};
  const rows = [
    ["API 서버", "응답함"],
    ["Firebase 연결", data.firebaseOk ? "정상" : "실패"],
    ["Firebase 응답", data.firebaseLatencyMs != null ? `${data.firebaseLatencyMs}ms` : "-"],
    ["마지막 하트비트", data.heartbeatAgeMs != null ? fmtAge(data.heartbeatAgeMs) : "없음"],
    ["마지막 갱신 시각", device.updatedAt ? fmtTime(device.updatedAt) : "-"],
    ["가동 시간", device.metrics?.uptimeSeconds ? `${Math.round(device.metrics.uptimeSeconds / 60)}분` : "-"],
    ["메모리 여유", device.metrics?.memAvailableMb ? `${device.metrics.memAvailableMb}MB` : "-"],
    ["로그 대기열", `${data.queue?.pending ?? 0}건`],
    ["마지막 오류", data.lastError ? `${data.lastError.message} (${fmtTime(data.lastError.at)})` : "없음"],
  ];
  grid.replaceChildren(...rows.flatMap(([key, value]) => [
    el("dt", { text: key }),
    el("dd", { text: String(value) }),
  ]));
  $("server-raw").textContent = JSON.stringify(data, null, 2);
}

export async function refreshStatus() {
  try {
    const data = await Api.status();
    render(data);
  } catch (error) {
    setPill("no connection");
    $("server-reason").textContent = `API에 연결하지 못했습니다: ${error.message}`;
    $("server-raw").textContent = String(error.message || error);
  }
}

export function initStatus() {
  $("server-refresh").addEventListener("click", refreshStatus);
  $("server-auto").addEventListener("change", event => {
    if (event.target.checked) startTimer(); else stopTimer();
  });
  $("api-base-label").textContent = APP_CONFIG.apiBase
    ? `API: ${APP_CONFIG.apiBase}`
    : "API: 같은 주소(/api)";
  refreshStatus();
  startTimer();
}

function startTimer() {
  stopTimer();
  timer = setInterval(refreshStatus, APP_CONFIG.statusPollMs);
}

function stopTimer() {
  if (timer) clearInterval(timer);
  timer = null;
}
