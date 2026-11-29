/* Single place for every deployment-specific value. */

export const APP_CONFIG = {
  /* 1) Platform project: school-timetable-view
        Firebase Auth, roles/{uid}, restrictions, autoReply, serverLogs,
        commandSettings, setting, deviceStatus, schoolSettings */
  platformFirebase: {
    apiKey: "AIzaSyCwequlIjEHwg-wfSmfqGOq8NPZQdPhwls",
    authDomain: "school-timetable-view.firebaseapp.com",
    databaseURL: "https://school-timetable-view-default-rtdb.firebaseio.com",
    projectId: "school-timetable-view",
    storageBucket: "school-timetable-view.firebasestorage.app",
    messagingSenderId: "877457073027",
    appId: "1:877457073027:web:887fb327caf76794184cb6",
    measurementId: "G-YQ0HC3E3M8",
  },

  /* 2) Scheduler project: school-scheduler-site
        schedules / SchedulerTS / SchedulerANCM (existing class data).
        databaseURL 은 기존 사이트의 설정값을 확인해 주세요.
        (표준 RTDB 주소: https://school-scheduler-site-default-rtdb.firebaseio.com) */
  schedulerFirebase: {
    apiKey: "AIzaSyDJkRcnDC98-_meOyBAL1Pxnfnqqobu0Sc",
    authDomain: "school-scheduler-site.firebaseapp.com",
    databaseURL: "https://school-scheduler-site-default-rtdb.firebaseio.com",
    projectId: "school-scheduler-site",
    appId: "1:795313018608:web:e27b73e0be3fbb9bccd435",
  },

  /* Termux API (Cloudflare Tunnel). 비워 두면 같은 주소로 요청합니다.
     예: "https://api.jjy0205.site" */
  apiBase: "",

  paths: {
    roles: "roles",
    restrictions: "restrictions",
    autoReply: "autoReply",
    commandSettings: "commandSettings",
    setting: "setting",
    serverLogs: "serverLogs",
    deviceStatus: "deviceStatus",
    schoolSettings: "schoolSettings",
    schedules: "schedules",
    exams: "SchedulerTS",
    notices: "SchedulerANCM",
    blockedUsers: "blockedUsers",
  },

  deviceId: "airgap-phone-1",
  statusPollMs: 15000,
  logPageSize: 20,
};

export function apiUrl(path) {
  const base = (APP_CONFIG.apiBase || "").replace(/\/$/, "");
  return `${base}${path}`;
}
