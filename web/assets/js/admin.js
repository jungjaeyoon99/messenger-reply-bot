import { ref, get, set, update, onValue } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-database.js";
import { platformDb } from "./firebase.js";
import { APP_CONFIG } from "./config.js";
import { authState, canBan, canTimeout, isAdmin, onAuthChange } from "./auth.js";
import { el, fmtTime, toast } from "./ui.js";

const $ = id => document.getElementById(id);
const RN = APP_CONFIG.paths.restrictions;

function guard() {
  if (!isAdmin()) {
    toast("관리자만 사용할 수 있습니다.", true);
    return false;
  }
  return true;
}

async function lookupUser() {
  const uid = $("admin-uid").value.trim();
  if (!uid) return toast("UID를 입력하세요.", true);
  const result = $("admin-result");
  result.hidden = false;
  result.textContent = "조회 중…";
  try {
    const roleSnap = await get(ref(platformDb, `${APP_CONFIG.paths.roles}/${uid}`));
    const bannedSnap = await get(ref(platformDb, `${RN}/banned/${uid}`));
    const timeoutSnap = await get(ref(platformDb, `${RN}/timeout/${uid}`));
    const info = {
      uid,
      role: roleSnap.val(),
      banned: bannedSnap.val(),
      timeout: timeoutSnap.val(),
    };
    result.textContent = JSON.stringify(info, null, 2);
  } catch (error) {
    result.textContent = `조회 실패: ${error.message}`;
  }
}

async function targetRole(uid) {
  try {
    const snapshot = await get(ref(platformDb, `${APP_CONFIG.paths.roles}/${uid}`));
    const value = snapshot.val();
    if (typeof value === "string") return value.trim().toLowerCase();
    if (value && typeof value === "object") return String(value.role || "").toLowerCase();
  } catch (error) {
    console.warn("target role lookup failed", error);
  }
  return "";
}

async function applySanction() {
  if (!guard()) return;
  const uid = $("admin-uid").value.trim();
  const kind = $("admin-kind").value;
  const reason = $("admin-reason").value.trim();
  const hours = Math.max(1, Number($("admin-hours").value) || 24);
  if (!uid) return toast("대상 UID를 입력하세요.", true);
  if (kind === "banned" && !canBan()) return toast("밴은 관리자만 가능합니다.", true);
  if (kind === "timeout" && !canTimeout()) return toast("타임아웃 권한이 없습니다.", true);

  const role = await targetRole(uid);
  if (role === "admin") return toast("관리자 계정은 제재할 수 없습니다.", true);
  if (role === "hrtc" && !canBan()) return toast("담임교사(hrtc) 계정은 관리자만 제재할 수 있습니다.", true);

  const now = Date.now();
  const payload = {
    reason: reason || "사유 미입력",
    createdAt: now,
    createdBy: authState.user?.uid || "",
    isActive: true,
    isDeleted: false,
  };
  if (kind === "timeout") {
    payload.expiresAt = now + hours * 3600 * 1000;
    payload.hours = hours;
  }
  try {
    await set(ref(platformDb, `${RN}/${kind}/${uid}`), payload);
    toast(kind === "banned" ? "밴을 적용했습니다." : `타임아웃 ${hours}시간을 적용했습니다.`);
    lookupUser();
  } catch (error) {
    toast(`제재 실패: ${error.message}`, true);
  }
}

async function clearSanction() {
  if (!guard()) return;
  const uid = $("admin-uid").value.trim();
  if (!uid) return toast("대상 UID를 입력하세요.", true);
  const now = Date.now();
  try {
    await update(ref(platformDb, `${RN}/timeout/${uid}`), { isActive: false, clearedAt: now, clearedBy: authState.user?.uid || "" });
    await update(ref(platformDb, `${RN}/banned/${uid}`), { isActive: false, clearedAt: now, clearedBy: authState.user?.uid || "" });
    toast("제재를 해제했습니다.");
    lookupUser();
  } catch (error) {
    toast(`해제 실패: ${error.message}`, true);
  }
}

function parseClasses(value) {
  return String(value || "")
    .split(",")
    .map(item => item.trim())
    .filter(Boolean);
}

async function addSchoolPolicy() {
  if (!guard()) return;
  const name = $("school-name").value.trim();
  const policy = $("school-policy").value;
  const classes = parseClasses($("school-classes").value);
  if (!name) return toast("학교 이름을 입력하세요.", true);
  const bucket = policy === "blocked" ? "blockedSchools" : "allowedSchools";
  try {
    await set(ref(platformDb, `${APP_CONFIG.paths.schoolSettings}/${bucket}/${name}`), {
      schoolName: name,
      classes,
      policy,
      isActive: true,
      createdAt: Date.now(),
      createdBy: authState.user?.uid || "",
    });
    toast(`${name} 을(를) ${policy === "blocked" ? "차단" : "허용"} 목록에 추가했습니다.`);
  } catch (error) {
    toast(`저장 실패: ${error.message}`, true);
  }
}

function renderSchoolList(value) {
  const container = $("school-list");
  const rows = [];
  for (const bucket of ["allowedSchools", "blockedSchools"]) {
    const items = value?.[bucket] || {};
    for (const [key, entry] of Object.entries(items)) {
      if (entry?.isActive === false) continue;
      const label = bucket === "allowedSchools" ? "허용" : "차단";
      rows.push(el("div", { class: "list-row" }, [
        el("div", { class: "row-main" }, [
          el("span", { text: `${label} · ${entry.schoolName || key}` }),
          el("small", { text: entry.classes?.length ? `학급: ${entry.classes.join(", ")}` : "모든 학급" }),
        ]),
        el("button", {
          class: "btn-delete", type: "button", text: "삭제",
          onclick: async () => {
            if (!guard()) return;
            if (!confirm(`${key} 정책을 삭제할까요?`)) return;
            await update(ref(platformDb, `${APP_CONFIG.paths.schoolSettings}/${bucket}/${key}`), {
              isActive: false, deletedAt: Date.now(), deletedBy: authState.user?.uid || "",
            });
            toast("삭제했습니다.");
          },
        }),
      ]));
    }
  }
  container.replaceChildren(...(rows.length ? rows : [el("div", { class: "muted", text: "등록된 학교 정책이 없습니다." })]));
}

async function checkRole() {
  const uid = $("role-uid").value.trim();
  if (!uid) return toast("UID를 입력하세요.", true);
  const box = $("role-result");
  box.hidden = false;
  try {
    const snapshot = await get(ref(platformDb, `${APP_CONFIG.paths.roles}/${uid}`));
    box.textContent = `roles/${uid} = ${JSON.stringify(snapshot.val())}`;
  } catch (error) {
    box.textContent = `조회 실패: ${error.message}`;
  }
}

export function initAdmin() {
  $("admin-apply").addEventListener("click", applySanction);
  $("admin-clear").addEventListener("click", clearSanction);
  $("admin-lookup").addEventListener("click", lookupUser);
  $("school-add").addEventListener("click", addSchoolPolicy);
  $("school-refresh").addEventListener("click", () => {
    get(ref(platformDb, APP_CONFIG.paths.schoolSettings)).then(s => renderSchoolList(s.val()));
  });
  $("role-check").addEventListener("click", checkRole);

  const attach = () => {
    if (!isAdmin()) {
      renderSchoolList(null);
      return;
    }
    onValue(
      ref(platformDb, APP_CONFIG.paths.schoolSettings),
      snapshot => renderSchoolList(snapshot.val()),
      error => console.warn("schoolSettings listener:", error?.message || error),
    );
  };
  onAuthChange(attach);
}
