/* Small DOM helpers shared by every tab. */

const noticeEl = () => document.getElementById("notice");
const toastEl = () => document.getElementById("toast");

export function notice(message, isError = false) {
  const el = noticeEl();
  if (!el) return;
  if (!message) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = message;
  el.classList.toggle("error", Boolean(isError));
}

let toastTimer = null;
export function toast(message, isError = false) {
  const el = toastEl();
  if (!el) return;
  el.hidden = false;
  el.textContent = message;
  el.classList.toggle("error", Boolean(isError));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
}

export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "html") node.innerHTML = value;
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (value !== null && value !== undefined && value !== false) {
      node.setAttribute(key, value === true ? "" : value);
    }
  }
  for (const child of [].concat(children)) {
    if (child === null || child === undefined) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function emailPrefix(email, length = 4) {
  if (!email) return "";
  return String(email).split("@")[0].slice(0, length);
}

export function todayKst() {
  const now = new Date();
  const kst = new Date(now.getTime() + (9 * 60 + now.getTimezoneOffset()) * 60000);
  return kst;
}

export function dateStatus(dateStr) {
  const today = todayKst();
  const todayKey = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  if (!dateStr) return { cls: "status-future", tag: "날짜 없음", expired: true };
  const target = new Date(`${dateStr}T00:00:00+09:00`);
  const base = new Date(`${todayKey}T00:00:00+09:00`);
  const days = Math.round((target - base) / 86400000);
  if (Number.isNaN(days)) return { cls: "status-future", tag: "날짜 확인", expired: false };
  if (days === 0) return { cls: "status-today", tag: "오늘", expired: false };
  if (days > 0 && days <= 3) return { cls: "status-d3", tag: `D-${days}`, expired: false };
  if (days > 3 && days <= 7) return { cls: "status-week", tag: `D-${days}`, expired: false };
  if (days > 7) return { cls: "status-future", tag: `D-${days}`, expired: false };
  return { cls: "status-expired", tag: `D+${Math.abs(days)}`, expired: true };
}

export function fmtTime(ms) {
  if (!ms) return "-";
  return new Date(ms).toLocaleString("ko-KR", { timeZone: "Asia/Seoul" });
}

export function fmtAge(ms) {
  if (ms === null || ms === undefined) return "-";
  const seconds = Math.round(ms / 1000);
  if (seconds < 60) return `${seconds}초 전`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}분 전`;
  return `${Math.round(minutes / 60)}시간 전`;
}

export function safeUrl(url) {
  if (!url) return "";
  return /^https?:\/\//i.test(url) ? url : "";
}
