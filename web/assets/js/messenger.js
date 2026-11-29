import { ref, get, set, update, onValue } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-database.js";
import { platformDb } from "./firebase.js";
import { APP_CONFIG } from "./config.js";
import { authState, isAdmin, onAuthChange } from "./auth.js";
import { el, toast } from "./ui.js";

const $ = id => document.getElementById(id);
const BASE = APP_CONFIG.paths.autoReply;

function guard() {
  if (!isAdmin()) {
    toast("관리자만 사용할 수 있습니다.", true);
    return false;
  }
  return true;
}

function keyFrom(value) {
  return String(value).replace(/[.#$\[\]/]/g, "_").slice(0, 120);
}

/* ---------------- 관리자 이름 (표시 전용) ---------------- */
function renderAdminNames(value) {
  const list = $("messenger-list");
  const entries = Object.entries(value || {});
  if (!entries.length) {
    list.replaceChildren(el("li", { class: "muted", text: "등록된 관리자 이름이 없습니다." }));
    return;
  }
  list.replaceChildren(...entries.map(([key, entry]) => el("li", { class: "chip" }, [
    el("span", { text: entry?.name || key }),
    el("button", {
      type: "button", text: "✕",
      onclick: async () => {
        if (!guard()) return;
        await update(ref(platformDb, `${BASE}/messengerAdmins/${key}`), {
          isActive: false, deletedAt: Date.now(), deletedBy: authState.user?.uid || "",
        });
      },
    }),
  ])));
}

async function addAdminName() {
  if (!guard()) return;
  const name = $("messenger-name").value.trim();
  if (!name) return toast("이름을 입력하세요.", true);
  const snapshot = await get(ref(platformDb, `${BASE}/messengerAdmins`));
  const existing = snapshot.val() || {};
  if (Object.values(existing).some(entry => entry?.isActive !== false && entry?.name === name)) {
    return toast("이미 등록된 이름입니다.", true);
  }
  await set(ref(platformDb, `${BASE}/messengerAdmins/${keyFrom(name)}`), {
    name,
    isActive: true,
    createdAt: Date.now(),
    createdBy: authState.user?.uid || "",
  });
  $("messenger-name").value = "";
  toast(`${name} 을(를) 추가했습니다. (표시용 이름입니다)`);
}

/* ---------------- 자동 응답 대상 채팅방 ---------------- */
function renderChats(value) {
  const box = $("chat-list");
  const entries = Object.entries(value || {}).filter(([, entry]) => entry?.isActive !== false);
  if (!entries.length) {
    box.replaceChildren(el("div", { class: "muted", text: "등록된 채팅방이 없습니다. 이 상태에서는 자동 응답하지 않습니다." }));
    return;
  }
  box.replaceChildren(...entries.map(([key, entry]) => el("div", { class: "list-row" }, [
    el("div", { class: "row-main" }, [
      el("span", { text: entry?.displayName || key }),
      el("small", { text: `chatId: ${key}` }),
    ]),
    el("button", {
      class: "btn-delete", type: "button", text: "삭제",
      onclick: async () => {
        if (!guard()) return;
        await update(ref(platformDb, `${BASE}/allowedChats/${key}`), {
          isActive: false, isDeleted: true, deletedAt: Date.now(), deletedBy: authState.user?.uid || "",
        });
      },
    }),
  ])));
}

async function addChat() {
  if (!guard()) return;
  const chatId = $("chat-id").value.trim();
  const name = $("chat-name").value.trim();
  if (!chatId) return toast("채팅방 ID를 입력하세요.", true);
  await set(ref(platformDb, `${BASE}/allowedChats/${keyFrom(chatId)}`), {
    chatId,
    displayName: name || chatId,
    isActive: true,
    isDeleted: false,
    createdAt: Date.now(),
    createdBy: authState.user?.uid || "",
  });
  $("chat-id").value = "";
  $("chat-name").value = "";
  toast("채팅방을 등록했습니다.");
}

/* ---------------- 제외 사용자 / 제외 날짜 ---------------- */
function renderExclusions(config) {
  const box = $("excluded-list");
  const rows = [];
  for (const [key, entry] of Object.entries(config?.excludedUsers || {})) {
    if (entry?.isActive === false) continue;
    rows.push(el("div", { class: "list-row" }, [
      el("div", { class: "row-main" }, [
        el("span", { text: `제외 사용자 · ${entry?.identifier || key}` }),
      ]),
      el("button", {
        class: "btn-delete", type: "button", text: "해제",
        onclick: async () => {
          if (!guard()) return;
          await update(ref(platformDb, `${BASE}/excludedUsers/${key}`), { isActive: false });
        },
      }),
    ]));
  }
  for (const [key, entry] of Object.entries(config?.excludedDates || {})) {
    if (entry?.isActive === false) continue;
    rows.push(el("div", { class: "list-row" }, [
      el("div", { class: "row-main" }, [el("span", { text: `제외 날짜 · ${key}` })]),
      el("button", {
        class: "btn-delete", type: "button", text: "해제",
        onclick: async () => {
          if (!guard()) return;
          await update(ref(platformDb, `${BASE}/excludedDates/${key}`), { isActive: false });
        },
      }),
    ]));
  }
  box.replaceChildren(...(rows.length ? rows : [el("div", { class: "muted", text: "설정된 제외 항목이 없습니다." })]));
}

async function addExcludedUser() {
  if (!guard()) return;
  const identifier = $("excluded-user").value.trim();
  if (!identifier) return toast("제외할 식별자를 입력하세요.", true);
  await set(ref(platformDb, `${BASE}/excludedUsers/${keyFrom(identifier)}`), {
    identifier, isActive: true, createdAt: Date.now(), createdBy: authState.user?.uid || "",
  });
  $("excluded-user").value = "";
  toast("제외 사용자를 추가했습니다.");
}

async function addExcludedDate() {
  if (!guard()) return;
  const date = $("excluded-date").value;
  if (!date) return toast("날짜를 선택하세요.", true);
  const key = date.replace(/-/g, "");
  await set(ref(platformDb, `${BASE}/excludedDates/${key}`), {
    date, isActive: true, createdAt: Date.now(), createdBy: authState.user?.uid || "",
  });
  toast(`${date} 을(를) 제외 날짜로 등록했습니다.`);
}

/* ---------------- 명령어 기본 설정 ---------------- */
async function saveCommandSettings() {
  if (!guard()) return;
  const payload = {
    schoolName: $("cmd-school").value.trim(),
    grade: Number($("cmd-grade").value) || 1,
    classNum: Number($("cmd-class").value) || 1,
    localCode: Number($("cmd-local-code").value) || 0,
    schoolCode: Number($("cmd-school-code").value) || 0,
    updatedAt: Date.now(),
    updatedBy: authState.user?.uid || "",
  };
  await set(ref(platformDb, `${APP_CONFIG.paths.commandSettings}/timetable`), payload);
  const box = $("cmd-result");
  box.hidden = false;
  box.textContent = `저장됨:\n${JSON.stringify(payload, null, 2)}`;
  toast("명령어 기본 설정을 저장했습니다.");
}

export function initMessenger() {
  $("messenger-add").addEventListener("click", addAdminName);
  $("chat-add").addEventListener("click", addChat);
  $("excluded-user-add").addEventListener("click", addExcludedUser);
  $("excluded-date-add").addEventListener("click", addExcludedDate);
  $("cmd-save").addEventListener("click", saveCommandSettings);

  const onError = error => console.warn("messenger config listener:", error?.message || error);

  const attach = () => {
    if (!isAdmin()) {
      renderAdminNames(null);
      renderChats(null);
      renderExclusions({});
      return;
    }
    onValue(ref(platformDb, `${BASE}/messengerAdmins`), s => renderAdminNames(s.val()), onError);
    onValue(ref(platformDb, `${BASE}/allowedChats`), s => renderChats(s.val()), onError);
    onValue(ref(platformDb, BASE), s => renderExclusions(s.val() || {}), onError);

    get(ref(platformDb, `${APP_CONFIG.paths.commandSettings}/timetable`)).then(snapshot => {
      const value = snapshot.val() || {};
      if (value.schoolName) $("cmd-school").value = value.schoolName;
      if (value.grade) $("cmd-grade").value = value.grade;
      if (value.classNum) $("cmd-class").value = value.classNum;
      if (value.localCode) $("cmd-local-code").value = value.localCode;
      if (value.schoolCode) $("cmd-school-code").value = value.schoolCode;
    }).catch(onError);
  };
  onAuthChange(attach);
}
