# Android 알림 중계 앱 계약

이 프로젝트에는 **Android 앱이 포함되어 있지 않습니다.** 기기 모델이 정해지지
않았고, 실제 알림 답장 가능 여부는 기기에서 검증해야 하기 때문입니다.
아래 계약을 만족하는 앱을 별도로 만들면 서버는 그대로 동작합니다.

## 필요한 Android 기능

1. `NotificationListenerService` — 카카오톡 알림 수신 (사용자가 설정에서 권한 허용)
2. 알림의 `RemoteInput` 액션 — **답장 액션이 있는 알림에만** 답장 가능
3. 알림에서 얻을 수 있는 대화 제목/패키지/메시지를 서버로 전달
4. 서버 응답을 받아 답장 액션으로 전송

불가능/보장 불가:

- 특정 채팅방에 "새 메시지 먼저 보내기"
- 알림에 없는 발신자 정보(Firebase UID) 를 알아내기
- 카카오톡 앱 화면을 대신 조작하는 자동화(정책 위반 및 불안정)

## 서버 ← 앱

```
POST /api/commands/execute
X-API-Key: <API_SHARED_SECRET>
Content-Type: application/json

{
  "chatId": "room-unique-id",      // 없으면 대화 제목 해시 사용
  "chatName": "1-2 단체방",
  "sender": "민수",                 // 알림에 표시된 이름
  "senderUid": null,               // 확인 가능할 때만
  "message": "/오늘시간표",
  "messageId": "notification-key", // 중복 방지용
  "receivedAt": 1795952099693
}
```

응답의 `reply` 를 답장으로 보냅니다. `replySent:false` 는 서버→앱 전송이
실패했거나 브리지가 설정되지 않았다는 뜻입니다.

## 서버 → 앱 (수동 전송용)

```
POST {MESSENGER_BRIDGE_URL}/reply
Authorization: Bearer <MESSENGER_BRIDGE_TOKEN>

{"chatId": "...", "messageId": "...", "text": "응답 본문"}
```

## 중복 처리

`messageId` 를 기준으로 앱에서 1회만 전송하세요. 서버는 같은 명령을 새 로그로
남기므로, 앱 쪽 중복 억제가 필요합니다.

## 테스트 스텁

`android/relay_stub.py` 는 실제 알림 대신 JSON 을 읽어 서버 계약을 검증하는
파이썬 스텁입니다.

```bash
python android/relay_stub.py --message "/오늘시간표" --chat-id testroom \
    --api-base http://127.0.0.1:8000 --api-key <API_SHARED_SECRET>
```
