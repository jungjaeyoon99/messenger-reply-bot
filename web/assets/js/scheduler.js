import { ref, get, set, update, push } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-database.js";
import { platformDb, schedulerDb, schedulerAuth } from "./firebase.js";
import { APP_CONFIG } from "./config.js";
import { Api, hasApiBase, isApiFallbackError } from "./api.js";
import { authState, canManageSchedules, canTimeout, canBan, isAdmin, onAuthChange } from "./auth.js";
import { el, emailPrefix, dateStatus, safeUrl, toast, notice } from "./ui.js";

const state = {
  schedules: [],
  editingId: null,
  showDeleted: false,
  loaded: false,
  apiNoticeShown: false,
};

const SUBJECTS = ["국어", "영어", "수학", "과학", "사회", "역사", "기술가정", "음악", "미술", "체육", "일반"];
const PRIORITY_LABEL = { low: "낮음", medium: "보통", high: "높음", crazy: "매우 높음" };

const $ = id => document.getElementById(id);

/* --- Termux API first, Firebase RTDB as the fallback ------------------
   The Termux API (APP_CONFIG.apiBase) writes with the Admin SDK, so it can
   touch any schedule. When that base is not configured, or the request never
   reaches a server (404/405/network error), we write the same record straight
   into the scheduler project's RTDB instead. That project's rules only accept
   writes where `authorUid === auth.uid`, so the fallback covers the signed-in
   user's OWN schedules; anything else still needs the API. */

const SCHEDULES_PATH = APP_CONFIG.paths.schedules;

/* Same format the server writes: KST ISO-8601, seconds precision. */
function kstStamp() {
  const kst = new Date(Date.now() + 9 * 3600 * 1000);
  const pad = value => String(value).padStart(2, "0");
  return `${kst.getUTCFullYear()}-${pad(kst.getUTCMonth() + 1)}-${pad(kst.getUTCDate())}`
    + `T${pad(kst.getUTCHours())}:${pad(kst.getUTCMinutes())}:${pad(kst.getUTCSeconds())}+09:00`;
}

/* The two Firebase projects are separate Auth pools, so the uid the scheduler
   project's rules compare against is schedulerAuth's, not the platform uid. */
function schedulerUid() {
  return schedulerAuth.currentUser?.uid || "";
}

function requireSchedulerUser() {
  const user = schedulerAuth.currentUser;
  if (!user) {
    const error = new Error(
      "일정 프로젝트(school-scheduler-site)에 로그인되어 있지 않아 Firebase에 직접 저장할 수 없습니다. 다시 로그인해 주세요.",
    );
    error.code = "scheduler-auth-missing";
    throw error;
  }
  return user;
}

function describeDbError(error) {
  const code = String(error?.code || "");
  const message = String(error?.message || "");
  if (/permission[\s_-]?denied/i.test(code) || /permission[\s_-]?denied/i.test(message)) {
    const wrapped = new Error(
      "Firebase 보안 규칙이 쓰기를 거부했습니다. 직접 저장은 같은 계정이 만든 일정(authorUid 일치)만 가능합니다.",
    );
    wrapped.code = "permission-denied";
    wrapped.cause = error;
    return wrapped;
  }
  return error;
}

/* The record fields shared by create and edit, matching SchedulePayload and
   database.rules.scheduler.json (date + content are required). */
function scheduleFields(payload, authorUid) {
  const record = {
    date: payload.date,
    subject: payload.subject || "일반",
    priority: payload.priority || "medium",
    content: payload.content,
    description: payload.description || "",
    link: payload.link || "",
  };
  if (authorUid) record.authorUid = authorUid;
  return record;
}

function assertOwnRecord(item, user) {
  if (item?.authorUid && item.authorUid === user.uid) return;
  const error = new Error(
    "이 일정의 authorUid 가 지금 로그인한 일정 계정과 달라 Firebase 보안 규칙이 직접 수정을 허용하지 않습니다. Termux API 주소(apiBase)를 설정하면 수정할 수 있습니다.",
  );
  error.code = "not-own-record";
  throw error;
}

async function createViaFirebase(payload) {
  const user = requireSchedulerUser();
  const authorEmail = authState.user?.email || "";
  const record = {
    ...scheduleFields(payload, user.uid),
    authorEmail,
    authorName: authorEmail.split("@")[0] || "학생",
    createdAt: kstStamp(),
    deleted: false,
    isDeleted: false,
  };
  try {
    const created = await push(ref(schedulerDb, SCHEDULES_PATH), record);
    return created.key;
  } catch (error) {
    throw describeDbError(error);
  }
}

async function updateViaFirebase(item, payload) {
  const user = requireSchedulerUser();
  assertOwnRecord(item, user);
  try {
    await update(ref(schedulerDb, `${SCHEDULES_PATH}/${item.id}`), {
      ...scheduleFields(payload),
      updatedAt: kstStamp(),
      updatedBy: user.uid,
    });
  } catch (error) {
    throw describeDbError(error);
  }
}

async function deleteViaFirebase(item) {
  const user = requireSchedulerUser();
  assertOwnRecord(item, user);
  try {
    await update(ref(schedulerDb, `${SCHEDULES_PATH}/${item.id}`), {
      deleted: true,
      isDeleted: true,
      deletedAt: kstStamp(),
      deletedBy: user.uid,
    });
  } catch (error) {
    throw describeDbError(error);
  }
}

async function restoreViaFirebase(item) {
  const user = requireSchedulerUser();
  assertOwnRecord(item, user);
  try {
    /* null removes the key in RTDB, which is what "not deleted" looks like. */
    await update(ref(schedulerDb, `${SCHEDULES_PATH}/${item.id}`), {
      deleted: false,
      isDeleted: false,
      deletedAt: null,
      deletedBy: null,
      updatedAt: kstStamp(),
      updatedBy: user.uid,
    });
  } catch (error) {
    throw describeDbError(error);
  }
}

/* Saved-by label under the form, so the user can tell which path took it. */
function setSaveStatus(kind, message) {
  const el = $("sc-save-status");
  if (!el) return;
  el.textContent = message || "";
  el.classList.toggle("error", kind === "error");
  el.classList.toggle("via-firebase", kind === "firebase");
}

function reportSave(via, action) {
  if (via === "firebase") {
    toast(`일정을 ${action}했습니다. (Firebase 직접 저장)`);
    setSaveStatus("firebase", "⚠️ Termux API 대신 Firebase RTDB에 직접 저장했습니다.");
  } else {
    toast(`일정을 ${action}했습니다.`);
    setSaveStatus("api", "✅ Termux API로 저장했습니다.");
  }
}

/* --- Save paths ------------------------------------------------------- */

async function saveNew(payload) {
  if (hasApiBase()) {
    try {
      const result = await Api.createSchedule({ ...payload, authorUid: authState.user.uid });
      return { via: "api", id: result?.id };
    } catch (error) {
      if (!isApiFallbackError(error)) throw error;
      console.warn("createSchedule 는 API에 닿지 못해 Firebase RTDB로 대체합니다:", error.message);
    }
  }
  return { via: "firebase", id: await createViaFirebase(payload) };
}

async function saveUpdate(item, payload) {
  if (hasApiBase()) {
    try {
      await Api.updateSchedule(item.id, payload);
      return { via: "api" };
    } catch (error) {
      if (!isApiFallbackError(error)) throw error;
      console.warn("updateSchedule 는 API에 닿지 못해 Firebase RTDB로 대체합니다:", error.message);
    }
  }
  await updateViaFirebase(item, payload);
  return { via: "firebase" };
}

async function saveDelete(item) {
  if (hasApiBase()) {
    try {
      await Api.deleteSchedule(item.id);
      return { via: "api" };
    } catch (error) {
      if (!isApiFallbackError(error)) throw error;
      console.warn("deleteSchedule 는 API에 닿지 못해 Firebase RTDB로 대체합니다:", error.message);
    }
  }
  await deleteViaFirebase(item);
  return { via: "firebase" };
}

async function saveRestore(item) {
  if (hasApiBase()) {
    try {
      await Api.restoreSchedule(item.id);
      return { via: "api" };
    } catch (error) {
      if (!isApiFallbackError(error)) throw error;
      console.warn("restoreSchedule 는 API에 닿지 못해 Firebase RTDB로 대체합니다:", error.message);
    }
  }
  await restoreViaFirebase(item);
  return { via: "firebase" };
}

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
  if (item.authorUid === authState.user.uid) return true;
  /* Legacy rows (and anything written through the Firebase fallback) carry the
     scheduler project's uid, which is what its rules check. */
  const uid = schedulerUid();
  return Boolean(uid) && item.authorUid === uid;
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
  /* includeDeleted is an admin-only view; RTDB reads are not role-gated, so
     keep the guard here instead of trusting the checkbox. */
  const includeDeleted = state.showDeleted && isAdmin();
  try {
    let rows;
    if (authState.user && hasApiBase()) {
      try {
        const result = await Api.schedules(includeDeleted);
        rows = result.schedules || [];
      } catch (error) {
        console.warn("API schedule load failed, falling back to RTDB:", error.message);
        rows = await loadFromDatabase(includeDeleted);
        notice("API에 연결하지 못해 Firebase에서 직접 읽었습니다. (편집 권한이 제한될 수 있습니다)", true);
      }
    } else {
      rows = await loadFromDatabase(includeDeleted);
      if (authState.user && !hasApiBase() && !state.apiNoticeShown) {
        state.apiNoticeShown = true;
        notice("Termux API(apiBase)가 설정되지 않아 Firebase에서 직접 읽고 저장합니다. 내가 등록한 일정만 수정할 수 있습니다.");
      }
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
  const editing = state.editingId
    ? state.schedules.find(item => item.id === state.editingId) || { id: state.editingId }
    : null;
  try {
    let result;
    if (editing) {
      result = await saveUpdate(editing, payload);
      reportSave(result.via, "수정");
    } else {
      result = await saveNew(payload);
      reportSave(result.via, "등록");
    }
    resetForm();
    await load();
  } catch (error) {
    setSaveStatus("error", `❌ ${error.message || "저장에 실패했습니다."}`);
    toast(error.message || "저장에 실패했습니다.", true);
  } finally {
    button.disabled = false;
  }
}

async function remove(item) {
  if (!confirm(`"${item.content || item.title}" 일정을 삭제할까요?\n(soft delete — 관리자는 나중에 복구할 수 있습니다.)`)) return;
  try {
    const result = await saveDelete(item);
    reportSave(result.via, "삭제(soft delete)");
    await load();
  } catch (error) {
    setSaveStatus("error", `❌ ${error.message || "삭제에 실패했습니다."}`);
    toast(error.message || "삭제에 실패했습니다.", true);
  }
}

async function restore(item) {
  try {
    const result = await saveRestore(item);
    reportSave(result.via, "복구");
    await load();
  } catch (error) {
    setSaveStatus("error", `❌ ${error.message || "복구에 실패했습니다."}`);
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
