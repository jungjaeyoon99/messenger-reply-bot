import { signInWithEmailAndPassword, signOut, onAuthStateChanged, sendPasswordResetEmail } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-auth.js";
import { ref, get } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-database.js";
import { platformAuth, schedulerAuth, platformDb } from "./firebase.js";
import { APP_CONFIG } from "./config.js";

const ROLE_LABELS = {
  admin: "관리자 (admin)",
  hrtc: "담임교사 (hrtc)",
  cp: "학급회장 (cp)",
};

export const authState = {
  user: null,
  role: "",
  restriction: null,
  schedulerSignedIn: false,
  ready: false,
};

const listeners = new Set();

export function onAuthChange(listener) {
  listeners.add(listener);
  listener(authState);
  return () => listeners.delete(listener);
}

function emit() {
  for (const listener of listeners) {
    try { listener(authState); } catch (error) { console.error(error); }
  }
}

export function roleLabel(role = authState.role) {
  return ROLE_LABELS[role] || (role ? role : "일반 사용자");
}

export function isAdmin(role = authState.role) {
  return role === "admin";
}

export function canManageSchedules(role = authState.role) {
  return ["admin", "hrtc", "cp"].includes(role);
}

export function canTimeout(role = authState.role) {
  return ["admin", "hrtc"].includes(role);
}

export function canBan(role = authState.role) {
  return role === "admin";
}

async function readRole(uid) {
  try {
    const snapshot = await get(ref(platformDb, `${APP_CONFIG.paths.roles}/${uid}`));
    const value = snapshot.val();
    if (typeof value === "string") return value.trim().toLowerCase();
    if (value && typeof value === "object") {
      return String(value.role || value.value || "").trim().toLowerCase();
    }
  } catch (error) {
    console.warn("role read failed", error);
  }
  return "";
}

async function readRestriction(uid) {
  const now = Date.now();
  const checks = [
    { kind: "banned", path: `${APP_CONFIG.paths.restrictions}/banned/${uid}` },
    { kind: "timeout", path: `${APP_CONFIG.paths.restrictions}/timeout/${uid}` },
  ];
  for (const check of checks) {
    try {
      const snapshot = await get(ref(platformDb, check.path));
      const value = snapshot.val();
      if (!value) continue;
      if (value.isActive === false) continue;
      if (typeof value.expiresAt === "number" && value.expiresAt > 0 && value.expiresAt < now) continue;
      return { kind: check.kind, ...value };
    } catch (error) {
      console.warn("restriction read failed", error);
    }
  }
  return null;
}

export async function signIn(email, password) {
  const credential = await signInWithEmailAndPassword(platformAuth, email, password);
  const uid = credential.user.uid;

  // The schedules live in the second project; sign in there too with the same
  // credentials so that project's Rules see an authenticated user.
  try {
    await signInWithEmailAndPassword(schedulerAuth, email, password);
    authState.schedulerSignedIn = true;
  } catch (error) {
    authState.schedulerSignedIn = false;
    console.warn("scheduler project sign-in failed:", error?.code || error);
  }

  authState.role = await readRole(uid);
  authState.restriction = await readRestriction(uid);
  emit();
  return credential.user;
}

export async function signOutEverywhere() {
  await Promise.allSettled([signOut(platformAuth), signOut(schedulerAuth)]);
  authState.schedulerSignedIn = false;
  authState.role = "";
  authState.restriction = null;
  emit();
}

export function resetPassword(email) {
  return sendPasswordResetEmail(platformAuth, email);
}

onAuthStateChanged(platformAuth, async user => {
  authState.user = user || null;
  if (!user) {
    authState.role = "";
    authState.restriction = null;
    authState.ready = true;
    emit();
    return;
  }
  if (!authState.role) authState.role = await readRole(user.uid);
  if (!authState.restriction) authState.restriction = await readRestriction(user.uid);
  authState.ready = true;
  emit();
});
