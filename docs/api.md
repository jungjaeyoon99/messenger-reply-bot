# API 명세 (Termux FastAPI)

Base: `http://127.0.0.1:8000` (외부는 Cloudflare Tunnel URL)
응답은 JSON. 오류는 `{"detail": "..."}` 형태(FastAPI 표준).

## 공개

| Method | Path | 설명 |
|---|---|---|
| GET | `/api/health` | 서버·Firebase 초기화 상태 |
| GET | `/api/status` | healthy / slow / bad / no connection 판정 |
| GET | `/api/schools?name=중계중` | 학교 검색 |
| GET | `/api/timetable?school=&grade=&class=&week=` | 학급 주간 시간표 |
| GET | `/api/timetable/week?...` | 위와 동일, days만 반환 |
| GET | `/api/teachers?school=&grade=&class=` | 담임 선생님 |
| GET | `/api/teachers/timetable` | **501** (pycomcigan 1.4.1 미지원) |
| GET | `/api/commands` | 명령어 목록 |
| POST | `/api/comcigan/fetch` | 컴시간 HTTP 중계 (허용 호스트만) |

## 내부 (X-API-Key)

| Method | Path | 설명 |
|---|---|---|
| POST | `/api/commands/execute` | 카카오톡 명령 수신·실행 |
| GET | `/api/internal/status` | 상태 + Firebase + 대기열 상세 |
| POST | `/api/internal/heartbeat` | 하트비트 즉시 전송 |
| POST | `/api/internal/logs/flush` | 로컬 대기열 → RTDB 재전송 |
| GET | `/api/internal/logs?limit=` | 최근 로그 |
| GET | `/api/internal/device` | 공기계 상태 |

## 브라우저 (Firebase ID 토큰)

| Method | Path | 권한 |
|---|---|---|
| GET | `/api/schedules?includeDeleted=` | 로그인 (삭제본은 admin) |
| POST | `/api/schedules` | 역할 보유자 |
| PATCH | `/api/schedules/{id}` | 작성자 또는 admin/hrtc/cp |
| DELETE | `/api/schedules/{id}` | 작성자 또는 admin/hrtc/cp (soft delete) |
| POST | `/api/schedules/{id}/restore` | admin |

### `POST /api/commands/execute`

```json
{
  "chatId": "kakao-room-id",
  "chatName": "1-2 단체방",
  "sender": "민수",
  "senderUid": "firebase-uid-or-null",
  "message": "/오늘시간표",
  "messageId": "relay-unique-id",
  "receivedAt": 1795952099693
}
```

응답:

```json
{
  "ok": true, "handled": true, "status": "success",
  "reply": "📅 12월 1일 (월) …",
  "replySent": true, "role": "cp", "accessGranted": true,
  "logId": "1795952099693-ab12cd34"
}
```

`handled:false` 는 명령어가 아니거나(자동 응답 제외 설정 등) 무시된 경우입니다.

## 상태 판정

| 상태 | 조건 |
|---|---|
| `healthy` | 하트비트 신선 + Firebase 정상 + 응답 빠름 |
| `slow` | 응답 지연(`SLOW_RESPONSE_MS`) 또는 일부 저하 |
| `bad` | Firebase 실패 또는 심한 지연(`BAD_RESPONSE_MS`) |
| `no connection` | 하트비트가 `HEARTBEAT_STALE_SECONDS` 이상 없음 |
