# Firebase Rules — DRAFT, DO NOT DEPLOY WITHOUT MERGING

These two files are **drafts written for review**. They are not the rules that
are live on either project today, and deploying them as-is can break the
existing sites.

| File | Project | Covers |
|---|---|---|
| `database.rules.platform.json` | `school-timetable-view` | roles, restrictions, serverLogs, deviceStatus, autoReply, commandSettings, setting, schoolSettings, users, blockedUsers, timetableLogs |
| `database.rules.scheduler.json` | `school-scheduler-site` | schedules, SchedulerTS, SchedulerANCM, log, SharedSpace*, TeacherUID |

## Before you deploy

1. Export the **current** rules of each project (Firebase console → Realtime
   Database → Rules) and keep a copy.
2. Merge the nodes below into that export instead of replacing the file. The
   live timetable site may rely on other paths (e.g. public timetable reads,
   `timetableLogs`) that are not reproduced here.
3. `schedules` / `SchedulerTS` / `SchedulerANCM` in `school-scheduler-site`
   stay **author-scoped** in this draft: a user may create and edit only their
   own records. Admin / hrtc / cp edits of other people's schedules go through
   the Termux API (`/api/schedules`), which uses the Admin SDK and verifies the
   caller's role first. That is why no cross-role write is granted here — the
   scheduler project cannot read `roles/{uid}` from the other project.
4. The server (Admin SDK) **bypasses** these rules. Rule changes never replace
   server-side authorisation checks.
5. Test in the Rules simulator with at least: a normal student, `hrtc`, `cp`,
   `admin`, a banned UID and a timed-out UID.

## Notes

- `serverLogs` is deliberately write-closed for clients; only the Termux server
  writes logs, and log content is never edited or deleted.
- `deviceStatus` is read-only for signed-in users.
- `TeacherUID` is not used by the new platform (decision 2026-11-29: roles come
  from `roles/{uid}` only). It stays read-only here so the existing scheduler
  page keeps working.
