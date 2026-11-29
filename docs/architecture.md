# 아키텍처

```
카카오톡 단체방
   │  (알림)
   ▼
Android 중계 앱 (NotificationListenerService + RemoteInput)   ← 별도 산출물
   │  POST /api/commands/execute   (X-API-Key)
   ▼
Termux · FastAPI  ── pycomcigan ──> 컴시간(comci.net)
   │  │                 └─ 웹은 /api/comcigan/fetch 중계로 Pyodide 에서 호출
   │  └─ Firebase Admin SDK
   │        ├─ school-timetable-view  (roles, restrictions, autoReply,
   │        │                           serverLogs, commandSettings, setting,
   │        │                           deviceStatus, blockedUsers)
   │        └─ school-scheduler-site  (schedules, SchedulerTS, SchedulerANCM)
   ▼
Cloudflare Tunnel (HTTPS)
   ▼
GitHub Pages 정적 웹 ── Firebase Auth / RTDB · /api/schedules
```

## 왜 두 프로젝트인가

- 실제 학급 숙제·시험범위·공지는 `school-scheduler-site` 에 살아 있습니다. 그대로 쓰는 것이 데이터 손실이 없습니다.
- 역할(`roles/{uid}`)과 새 플랫폼 데이터는 `school-timetable-view` 에 있습니다.
- Firebase Security Rules 는 **프로젝트 경계를 넘어 다른 프로젝트를 읽을 수 없습니다.**
  그래서 `school-scheduler-site` 의 규칙만으로는 "관리자인지"를 알 수 없습니다.
  → 다른 사람 일정을 고치는 권한이 필요한 작업은 서버(`/api/schedules`)가
  ID 토큰을 검증하고 역할을 확인한 뒤 Admin SDK 로 수행합니다.

## 신뢰 경계

| 경계 | 보호 |
|---|---|
| 브라우저 | 신뢰하지 않음. UI 숨김은 편의일 뿐, 판단은 Rules + 서버 |
| 서버 내부 API | `X-API-Key` 공유 비밀값 (상수 시간 비교) |
| 브라우저 → 서버 쓰기 | Firebase ID 토큰 + `roles/{uid}` 확인 |
| 공기계 노출 | Cloudflare Tunnel, 127.0.0.1 바인딩, 요청 제한 |
| 로그 | 클라이언트 쓰기 금지, 서버만 기록 |

## 카카오톡 연동의 한계 (검토 결과)

- 알림 수신: `NotificationListenerService` 필요 (사용자가 권한 허용).
- 알림 답장: 카카오톡 알림에 **답장 액션(RemoteInput)이 있을 때만** 가능.
- 새 메시지 먼저 보내기: 보장되지 않음 → 설계에서 제외.
- 채팅방 식별: 알림의 대화 제목/ID 범위에 한정. 등록된 채팅방만 응답.
- 발신자 → Firebase UID: 알림만으로는 신뢰 불가 → `senderUid` 는 추정하지 않고
  중계 앱이 확인 가능한 경우에만 전달하며, 없으면 `null` 로 기록합니다.
  따라서 **관리자 명령어는 senderUid 가 확인될 때만** 실행됩니다.
