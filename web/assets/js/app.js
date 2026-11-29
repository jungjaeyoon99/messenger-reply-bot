import { authState, onAuthChange, signIn, signOutEverywhere, resetPassword } from "./auth.js";
import { initScheduler } from "./scheduler.js";
import { initStatus, refreshStatus } from "./status.js";
import { initAdmin } from "./admin.js";
import { initMessenger } from "./messenger.js";
import { initLogs } from "./logs.js";
import { notice, toast } from "./ui.js";
import { isAdmin } from "./auth.js";

const $ = id => document.getElementById(id);

function switchTab(name) {
  document.querySelectorAll(".tab-btn").forEach(button => {
    button.classList.toggle("active", button.dataset.tab === name);
  });
  document.querySelectorAll(".tab-content").forEach(section => {
    section.classList.toggle("active", section.id === `tab-${name}`);
  });
  if (name === "server") refreshStatus();
}

function wireTabs() {
  document.querySelectorAll(".tab-btn").forEach(button => {
    button.addEventListener("click", () => {
      if (button.hidden) return;
      switchTab(button.dataset.tab);
    });
  });
}

function applyRoleUi() {
  const loggedIn = Boolean(authState.user);
  $("btn-login").hidden = loggedIn;
  $("btn-logout").hidden = !loggedIn;
  $("login-card").hidden = loggedIn;

  const label = $("auth-status");
  if (!authState.ready) label.textContent = "로그인 상태 확인 중";
  else if (!loggedIn) label.textContent = "비로그인 (조회 전용)";
  else if (authState.restriction) {
    label.textContent = `${authState.user.email || "로그인됨"} · 이용 제한(${authState.restriction.kind})`;
  } else {
    label.textContent = `${authState.user.email || "로그인됨"} · ${authState.role || "역할 없음"}`;
  }

  document.querySelectorAll('[data-role="admin"]').forEach(node => {
    node.hidden = !isAdmin();
    if (node.classList.contains("tab-btn") && node.hidden &&
        node.classList.contains("active")) {
      switchTab("scheduler");
    }
  });

  if (authState.restriction) {
    notice(
      authState.restriction.kind === "banned"
        ? "이 계정은 밴 상태입니다. 관리자에게 문의하세요."
        : `이 계정은 ${new Date(authState.restriction.expiresAt || 0).toLocaleString("ko-KR")} 까지 타임아웃 상태입니다.`,
      true,
    );
  } else {
    notice("");
  }
}

function wireAuth() {
  $("btn-login").addEventListener("click", () => {
    $("login-card").hidden = false;
    $("login-email").focus();
  });

  $("btn-submit-login").addEventListener("click", async () => {
    const email = $("login-email").value.trim();
    const password = $("login-password").value;
    if (!email || !password) return toast("이메일과 비밀번호를 입력하세요.", true);
    const button = $("btn-submit-login");
    button.disabled = true;
    try {
      await signIn(email, password);
      $("login-password").value = "";
      toast("로그인했습니다.");
      if (!authState.schedulerSignedIn) {
        notice("일정 데이터 프로젝트(school-scheduler-site)에는 같은 계정으로 로그인하지 못했습니다. 일정 편집이 제한될 수 있습니다.", true);
      }
    } catch (error) {
      toast(`로그인 실패: ${error.code || error.message}`, true);
    } finally {
      button.disabled = false;
    }
  });

  $("btn-logout").addEventListener("click", async () => {
    await signOutEverywhere();
    toast("로그아웃했습니다.");
  });

  $("btn-reset-password").addEventListener("click", async () => {
    const email = $("login-email").value.trim();
    if (!email) return toast("이메일을 입력하세요.", true);
    try {
      await resetPassword(email);
      toast("비밀번호 재설정 메일을 보냈습니다.");
    } catch (error) {
      toast(`재설정 실패: ${error.code || error.message}`, true);
    }
  });

  $("login-password").addEventListener("keydown", event => {
    if (event.key === "Enter") $("btn-submit-login").click();
  });
}

function boot() {
  wireTabs();
  wireAuth();
  onAuthChange(applyRoleUi);
  initScheduler();
  initStatus();
  initAdmin();
  initMessenger();
  initLogs();
  switchTab("scheduler");
}

document.addEventListener("DOMContentLoaded", boot);
