import { ref, get, set, update } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-database.js";
import { platformDb, schedulerDb } from "./firebase.js";
import { APP_CONFIG } from "./config.js";
import { Api } from "./api.js";
import { authState, canManageSchedules, canTimeout, canBan, isAdmin, onAuthChange } from "./auth.js";
import { el, emailPrefix, dateStatus, safeUrl, toast, notice } from "./ui.js";

const state = {
  schedules: [],
  editingId: null,
  showDeleted: false,
  loaded: false,
};

const SUBJECTS = ["국어", "영어", "수학", "과학", "사회", "역사", "기술가정", "음악", "미술", "체육", "일반"];
const PRIORITY_LABEL = { low: "낮음", medium: "보통", high: "높음", crazy: "매우 높음" };

const $ = id => document.getElementById(id);

function isDeleted(item) {
  return Boolean(item.deleted || item.isDeleted);
}

function authorLabel(item) {
  const prefix = emailPrefix(item.authorEmail);
  if (prefix) return `작성자: ${item.authorName || "학생"} (${prefix})`;
  return `작성자: ${item.authorName || "학생"}`;
}

function canEdit(item) {
  if (!authState.user) return false;
  if (canManageSchedules()) return true;
  return item.authorUid === authState.user.uid;
}

async function loadFromDatabase(includeDeleted) {
  const snapshot = await get(ref(schedulerDb, APP_CONFIG.paths.schedules));
  const raw = snapshot.val() || {};
  return Object.entries(raw)
    .map(([id, value]) => ({ id, ...(value || {}) }))
    .filter(item => includeDeleted || !isDeleted(item))
    .sort((a, b) => String(a.date || "").localeCompare(String(b.date || "")));
}

async function load() {
  const feed = $("schedule-feed");
  feed.replaceChildren(el("div", { class: "muted center", text: "일정을 불러오는 중입니다…" }));
  try {
    let rows;
    if (authState.user) {
      try {
        const result = await Api.schedules(state.showDeleted);
        rows = result.schedules || [];
      } catch (error) {
        console.warn("API schedule load failed, falling back to RTDB:", error.message);
        rows = await loadFromDatabase(state.showDeleted);
        notice("API에 연결하지 못해 Firebase에서 직접 읽었습니다. (편집 권한이 제한될 수 있습니다)", true);
      }
    } else {
      rows = await loadFromDatabase(false);
    }
    state.schedules = rows;
    state.loaded = true;
    render();
  } catch (error) {
    const message = authState.user
      ? `일정을 불러오지 못했습니다: ${error.message}`
      : "로그인하면 일정을 볼 수 있습니다.";
    feed.replaceChildren(el("div", { class: "muted center", text: message }));
  }
}

function buildCard(item) {
  const status = dateStatus(item.date);
  const priority = item.priority || "medium";
  const deleted = isDeleted(item);
  const card = el("div", {
    class: `schedule-card ${deleted ? "is-deleted" : status.cls}`,
  });

  const header = el("div", { class: "card-header" }, [
    el("span", { class: "badge-subject", text: item.subject || "일반" }),
    el("span", { class: `badge-priority ${priority}`, text: `중요도: ${PRIORITY_LABEL[priority] || priority}` }),
    el("span", { class: "date-badge", text: `${deleted ? "삭제됨" : status.tag} (${item.date || "날짜 없음"})` }),
  ]);

  const title = el("div", { class: "card-title", text: item.content || item.title || "" });

  const detailsId = `details-${item.id}`;
  const details = el("div", { class: "card-details hidden", id: detailsId });
  if (item.description) details.append(el("div", { text: `📝 ${item.description}` }));
  const link = safeUrl(item.link);
  if (link) {
    details.append(el("div", {}, [
      el("span", { text: "🔗 " }),
      el("a", { href: link, target: "_blank", rel: "noopener noreferrer", text: link }),
    ]));
  }
  if (!item.description && !link) details.append(el("div", { class: "muted", text: "추가 정보가 없습니다." }));

  const actions = el("div", { class: "action-buttons" }, [
    el("button", {
      class: "btn-toggle", type: "button", text: "🔍 내용 보기",
      onclick: () => details.classList.toggle("hidden"),
    }),
  ]);

  if (deleted) {
    if (isAdmin()) {
      actions.append(el("button", {
        class: "btn-edit", type: "button", text: "♻️ 복구",
        onclick: () => restore(item),
      }));
    }
  } else {
    if (canEdit(item)) {
      actions.append(el("button", {
        class: "btn-edit", type: "button", text: "✏️ 편집",
        onclick: () => startEdit(item),
      }));
      actions.append(el("button", {
        class: "btn-delete", type: "button", text: "🗑️ 삭제",
        onclick: () => remove(item),
      }));
    }
    if (item.authorUid && (canTimeout() || canBan())) {
      actions.append(el("button", {
        class: "btn-sanction", type: "button", text: "⛔ 작성자 타임아웃",
        onclick: () => sanction(item.authorUid, "timeout"),
      }));
      if (canBan()) {
        actions.append(el("button", {
          class: "btn-sanction", type: "button", text: "🚫 작성자 밴",
          onclick: () => sanction(item.authorUid, "banned"),
        }));
      }
    }
  }

  const footer = el("div", { class: "card-footer" }, [
    el("span", { text: authorLabel(item) }),
    actions,
  ]);

  card.append(header, title, details, footer);
  return card;
}

function render() {
  const feed = $("schedule-feed");
  const rows = state.schedules;
  if (!rows.length) {
    feed.replaceChildren(el("div", { class: "muted center", text: "등록된 일정이 없습니다." }));
    return;
  }
  const visible = rows.filter(item => state.showDeleted || !isDeleted(item));
  const sorted = [...visible].sort((a, b) => {
    const aStatus = dateStatus(a.date);
    const bStatus = dateStatus(b.date);
    if (aStatus.expired !== bStatus.expired) return aStatus.expired ? 1 : -1;
    return String(a.date || "").localeCompare(String(b.date || ""));
  });
  feed.replaceChildren(...sorted.map(buildCard));
}

function startEdit(item) {
  state.editingId = item.id;
  $("sc-date").value = item.date || "";
  if (item.subject && !SUBJECTS.includes(item.subject)) {
    const option = el("option", { value: item.subject, text: item.subject });
    $("sc-subject").append(option);
  }
  $("sc-subject").value = item.subject || "일반";
  $("sc-priority").value = item.priority || "medium";
  $("sc-content").value = item.content || item.title || "";
  $("sc-description").value = item.description || "";
  $("sc-link").value = item.link || "";
  $("sc-cancel-edit").hidden = false;
  $("sc-edit-hint").textContent = "편집 중입니다.";
  $("sc-content").focus();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetForm() {
  state.editingId = null;
  $("schedule-form").reset();
  $("sc-priority").value = "medium";
  $("sc-cancel-edit").hidden = true;
  $("sc-edit-hint").textContent = "";
}

async function submitForm(event) {
  event.preventDefault();
  if (!authState.user) {
    toast("로그인이 필요합니다.", true);
    return;
  }
  const payload = {
    date: $("sc-date").value,
    subject: $("sc-subject").value,
    priority: $("sc-priority").value,
    content: $("sc-content").value.trim(),
    description: $("sc-description").value.trim(),
    link: $("sc-link").value.trim(),
  };
  if (!payload.date || !payload.content) {
    toast("날짜와 제목을 입력하세요.", true);
    return;
  }
  const button = $("sc-submit");
  button.disabled = true;
  try {
    if (state.editingId) {
      await Api.updateSchedule(state.editingId, payload);
      toast("일정을 수정했습니다.");
    } else {
      await Api.createSchedule({
        ...payload,
        authorUid: authState.user.uid,
      });
      toast("일정을 등록했습니다.");
    }
    resetForm();
    await load();
  } catch (error) {
    toast(error.message || "저장에 실패했습니다.", true);
  } finally {
    button.disabled = false;
  }
}

async function remove(item) {
  if (!confirm(`"${item.content || item.title}" 일정을 삭제할까요?\n(soft delete — 관리자는 나중에 복구할 수 있습니다.)`)) return;
  try {
    await Api.deleteSchedule(item.id);
    toast("삭제했습니다. (soft delete)");
    await load();
  } catch (error) {
    toast(error.message || "삭제에 실패했습니다.", true);
  }
}

async function restore(item) {
  try {
    await Api.restoreSchedule(item.id);
    toast("일정을 복구했습니다.");
    await load();
  } catch (error) {
    toast(error.message || "복구에 실패했습니다.", true);
  }
}

async function roleOf(uid) {
  try {
    const snapshot = await get(ref(platformDb, `${APP_CONFIG.paths.roles}/${uid}`));
    const value = snapshot.val();
    if (typeof value === "string") return value.trim().toLowerCase();
    if (value && typeof value === "object") return String(value.role || "").toLowerCase();
  } catch (error) {
    console.warn("role lookup failed", error);
  }
  return "";
}

async function sanction(uid, kind) {
  const role = await roleOf(uid);
  if (role === "admin") return toast("관리자 계정은 제재할 수 없습니다.", true);
  if (role === "hrtc" && !canBan()) return toast("담임교사(hrtc) 계정은 관리자만 제재할 수 있습니다.", true);
  const target = prompt(
    kind === "banned"
      ? "밴 사유를 입력하세요 (관리자만 가능)"
      : "타임아웃 사유를 입력하세요",
  );
  if (target === null) return;
  let hours = 24;
  if (kind === "timeout") {
    const answer = prompt("타임아웃 기간(시간)", "24");
    if (answer === null) return;
    hours = Math.max(1, Number(answer) || 24);
  }
  const now = Date.now();
  const payload = {
    reason: target || "사유 미입력",
    createdAt: now,
    createdBy: authState.user?.uid || "",
    isActive: true,
  };
  if (kind === "timeout") payload.expiresAt = now + hours * 3600 * 1000;
  try {
    await set(ref(platformDb, `${APP_CONFIG.paths.restrictions}/${kind}/${uid}`), payload);
    toast(kind === "banned" ? "밴을 적용했습니다." : `타임아웃 ${hours}시간을 적용했습니다.`);
  } catch (error) {
    toast(`제재 적용 실패: ${error.message}`, true);
  }
}

function applyRoleUi() {
  const badge = $("schedule-role-badge");
  const toggle = $("deleted-toggle-wrap");
  if (!authState.user) {
    badge.textContent = "비로그인 (조회 전용)";
  } else {
    badge.textContent = `${authState.user.email || "로그인됨"} · ${authState.role || "역할 없음"}`;
  }
  toggle.hidden = !isAdmin();
}

export function initScheduler() {
  $("schedule-form").addEventListener("submit", submitForm);
  $("sc-cancel-edit").addEventListener("click", resetForm);
  $("sc-reload").addEventListener("click", load);
  $("sc-show-deleted").addEventListener("change", event => {
    state.showDeleted = event.target.checked;
    load();
  });
  $("sc-date").value = new Date().toISOString().slice(0, 10);

  onAuthChange(() => {
    applyRoleUi();
    if (state.loaded) load();
  });

  load();
  return { reload: load };
}
