import { initializeApp, getApps, getApp } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-app.js";
import { getAuth } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-auth.js";
import { getDatabase } from
  "https://www.gstatic.com/firebasejs/10.14.1/firebase-database.js";
import { APP_CONFIG } from "./config.js";

/* Two Firebase projects stay separate on purpose (decision 2026-11-29):
   - platformApp  : school-timetable-view  (auth, roles, platform data)
   - schedulerApp : school-scheduler-site  (existing class schedules) */

const platformName = "platform";
const schedulerName = "scheduler";

export const platformApp = getApps().some(app => app.name === platformName)
  ? getApp(platformName)
  : initializeApp(APP_CONFIG.platformFirebase, platformName);

export const schedulerApp = getApps().some(app => app.name === schedulerName)
  ? getApp(schedulerName)
  : initializeApp(APP_CONFIG.schedulerFirebase, schedulerName);

export const platformAuth = getAuth(platformApp);
export const schedulerAuth = getAuth(schedulerApp);
export const platformDb = getDatabase(platformApp);
export const schedulerDb = getDatabase(schedulerApp);

console.info("[firebase] platform:", APP_CONFIG.platformFirebase.projectId,
  "/ scheduler:", APP_CONFIG.schedulerFirebase.projectId);
