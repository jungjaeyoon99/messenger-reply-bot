# Firebase RTDB 데이터 구조

## school-scheduler-site (기존, 그대로 사용)

```
schedules/{id}
  date            "2026-12-01"          (YYYY-MM-DD)
  subject         "수학"
  priority        "low|medium|high|crazy"
  content         "문제집 20~30번"
  description     "상세 설명"
  link            "https://..."
  authorUid       "firebase uid"        ← 필수
  authorName      "이메일 앞부분"
  createdAt       ISO 문자열
  updatedAt       ISO 문자열 (수정 시)
  updatedBy       uid
  deleted         true|false            ← 기존 사이트 규칙
  isDeleted       true|false            ← 새 규칙 (SEOUL: 둘 다 기록)
  deletedAt       ISO 문자열
  deletedBy       uid

SchedulerTS/{examId}
  examTitle, createdAt, authorUid, deleted, isDeleted
  examDate        "2026-12-09" (선택, 새 필드 - /시험범위 정렬에 사용)
  items/{itemId}
    subject, rangeText, link, createdAt, authorUid, deleted

SchedulerANCM/{noticeId}
  title, content, link, createdAt, authorUid, deleted

TeacherUID/{uid}   기존 스케줄러 사이트의 권한 값 (새 플랫폼은 사용하지 않음)
log/LoginTime|PasswordChange|AlarmSet, SharedSpacePublic|Private|Index
```

## school-timetable-view (플랫폼)

```
roles/{uid}                 "admin" | "hrtc" | "cp"      ← 유일한 역할 소스
restrictions/
  banned/{uid}     { reason, createdAt, createdBy, isActive, clearedAt? }
  timeout/{uid}    { reason, createdAt, createdBy, expiresAt, hours, isActive }
serverLogs/{logId}
  command, sender, senderUid|null, chatId, chatName, messageId,
  receivedAt, executedAt, completedAt, status, executionTime,
  stdout, stderr, error, accessGranted, deviceId
deviceStatus/airgap-phone-1
  status, updatedAt, startedAt, services{api,firebase,tunnel},
  lastError, metrics{uptimeSeconds, memAvailableMb, loadAvg1, pid}
autoReply/
  enabled          true|false
  allowedChats/{chatId}   { displayName, isActive, createdAt, createdBy }
  excludedUsers/{key}     { identifier, isActive, ... }
  excludedDates/YYYYMMDD  { date, isActive, ... }
  messengerAdmins/{key}   { name, isActive, ... }   ← 표시용, 권한 아님
commandSettings/
  timetable        { schoolName, grade, classNum, localCode, schoolCode }
  setting          { defaultKey }
setting/{key}      { link } 또는 문자열
schoolSettings/
  allowedSchools/{schoolName}  { classes[], policy, isActive }
  blockedSchools/{schoolName}  { classes[], policy, isActive }
users/{uid}        프로필 캐시 (선택)
blockedUsers/{uid} 기존 시간표 사이트의 차단 플래그
timetableLogs/{uid}/{pushId}  기존 시간표 사이트 로그
```

## Soft delete 원칙

- 새 코드는 `isDeleted` 와 기존 `deleted` 를 **함께** 기록하고, 읽을 때 둘 중 하나만 참이어도 삭제로 봅니다.
- 목록 조회에서 삭제 항목은 제외, 관리자는 `includeDeleted=true` 로 조회하고 복구할 수 있습니다.
- 로그(`serverLogs`)는 수정·삭제 UI를 제공하지 않습니다(감사 기록).
