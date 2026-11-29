import { ref, get } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-database.js";
import { platformDb } from "./firebase.js";
import { APP_CONFIG } from "./config.js";
import { isAdmin, onAuthChange } from "./auth.js";
import { el, fmtTime, toast } from "./ui.js";

const $ = id => document.getElementById(id);
const state = { all: [], shown: 0 };

const STATUS_LABEL = {
  success: "성공",
  denied: "권한 없음",
  error: "오류",
  skipped: "건너뜀",
  restricted: "제재됨",
  unsupported: "미지원",
  bad_request: "입력 오류",
  upstream_error: "외부 오류",
  unknown_command: "알 수 없음",
  received: "수신",
};

function matches(log) {
  const command = $("logs-filter-command").value.trim();
  const sender = $("logs-filter-sender").value.trim();
  const status = $("logs-filter-status").value;
  const date = $("logs-filter-date").value;

  if (command && !String(log.command || "").includes(command)) return false;
  if (sender && !String(log.sender || "").includes(sender)) return false;
  if (status) {
    if (status === "success" && log.status !== "success") return false;
    if (status === "error" && !["error", "upstream_error", "bad_request", "unsupported"].includes(log.status)) return false;
    if (status === "denied" && log.status !== "denied") return false;
    if (status === "skipped" && log.status !== "skipped") return false;
  }
  if (date) {
    const day = new Date(log.receivedAt || 0).toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });
    if (day !== date) return false;
  }
  return true;
}

function rowFor(log) {
  const failed = ["error", "upstream_error", "denied", "bad_request"].includes(log.status);
  const row = el("div", { class: "list-row" }, [
    el("div", { class: "row-main" }, [
      el("span", { text: `${log.command || "-"} · ${log.sender || "발신자 미상"} → ${STATUS_LABEL[log.status] || log.status}` }),
      el("small", { text: `${fmtTime(log.receivedAt)} · ${log.executionTime ? `${log.executionTime}ms` : "-"}` }),
    ]),
    el("button", {
      class: failed ? "btn-delete" : "btn-toggle", type: "button", text: "상세",
      onclick: () => showDetail(log),
    }),
  ]);
  if (failed) row.style.background = "#fdecea";
  return row;
}

function showDetail(log) {
  const box = $("logs-detail");
  box.hidden = false;
  const { logId, ...rest } = log;
  box.textContent = JSON.stringify({ logId, ...rest }, null, 2);
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function render() {
  const filtered = state.all.filter(matches);
  const page = filtered.slice(0, state.shown);
  const container = $("logs-list");
  if (!page.length) {
    container.replaceChildren(el("div", { class: "muted center", text: "조건에 맞는 로그가 없습니다." }));
  } else {
    container.replaceChildren(...page.map(rowFor));
  }
  const more = $("logs-more");
  more.hidden = filtered.length <= state.shown;
  more.textContent = `더 보기 (${state.shown}/${filtered.length})`;
}

async function loadLogs() {
  if (!isAdmin()) {
    $("logs-list").replaceChildren(el("div", { class: "muted center", text: "관리자만 로그를 볼 수 있습니다." }));
    return;
  }
  $("logs-list").replaceChildren(el("div", { class: "muted center", text: "로그를 불러오는 중입니다…" }));
  try {
    const snapshot = await get(ref(platformDb, APP_CONFIG.paths.serverLogs));
    const raw = snapshot.val() || {};
    state.all = Object.entries(raw)
      .map(([logId, value]) => ({ logId, ...(value || {}) }))
      .sort((a, b) => (b.receivedAt || 0) - (a.receivedAt || 0));
    state.shown = APP_CONFIG.logPageSize;
    render();
  } catch (error) {
    $("logs-list").replaceChildren(el("div", { class: "muted center", text: `로그를 읽지 못했습니다: ${error.message}` }));
    toast("로그 조회 권한을 확인하세요.", true);
  }
}

export function initLogs() {
  $("logs-refresh").addEventListener("click", loadLogs);
  $("logs-more").addEventListener("click", () => {
    state.shown += APP_CONFIG.logPageSize;
    render();
  });
  for (const id of ["logs-filter-command", "logs-filter-sender", "logs-filter-status", "logs-filter-date"]) {
    $(id).addEventListener("input", () => { state.shown = APP_CONFIG.logPageSize; render(); });
    $(id).addEventListener("change", () => { state.shown = APP_CONFIG.logPageSize; render(); });
  }
  onAuthChange(() => {
    if (isAdmin()) loadLogs();
    else $("logs-list").replaceChildren(el("div", { class: "muted center", text: "관리자만 로그를 볼 수 있습니다." }));
  });
  return { reload: loadLogs };
}
