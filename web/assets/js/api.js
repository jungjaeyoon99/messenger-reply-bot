import { platformAuth } from "./firebase.js";
import { apiUrl } from "./config.js";

async function currentToken() {
  const user = platformAuth.currentUser;
  if (!user) return null;
  try {
    return await user.getIdToken();
  } catch {
    return null;
  }
}

export async function apiFetch(path, options = {}) {
  const token = options.token === false ? null : await currentToken();
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(apiUrl(path), {
    method: options.method || "GET",
    headers,
    body: options.body ? JSON.stringify(options.body) : undefined,
    cache: "no-store",
  });

  let payload = null;
  const text = await response.text();
  try { payload = text ? JSON.parse(text) : null; } catch { payload = { raw: text }; }

  if (!response.ok) {
    const message = payload?.detail || payload?.message || `API ${response.status}`;
    const error = new Error(typeof message === "string" ? message : JSON.stringify(message));
    error.status = response.status;
    error.payload = payload;
    throw error;
  }
  return payload;
}

export const Api = {
  health: () => apiFetch("/api/health", { token: false }),
  status: () => apiFetch("/api/status", { token: false }),
  internalStatus: () => apiFetch("/api/internal/status"),
  schedules: (includeDeleted = false) =>
    apiFetch(`/api/schedules?includeDeleted=${includeDeleted ? "true" : "false"}`),
  createSchedule: (body) => apiFetch("/api/schedules", { method: "POST", body }),
  updateSchedule: (id, body) =>
    apiFetch(`/api/schedules/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  deleteSchedule: (id) =>
    apiFetch(`/api/schedules/${encodeURIComponent(id)}`, { method: "DELETE" }),
  restoreSchedule: (id) =>
    apiFetch(`/api/schedules/${encodeURIComponent(id)}/restore`, { method: "POST" }),
};
