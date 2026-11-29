# Android 중계 앱 (별도 구현 필요)

이 폴더에는 **앱 코드가 아니라 계약과 테스트 스텁**만 있습니다.
실제 앱은 기기가 정해진 뒤 Kotlin 으로 구현하고 실기기에서 검증해야 합니다.

- 계약 문서: [../docs/android-bridge.md](../docs/android-bridge.md)
- 스텁: `relay_stub.py` (실제 알림 대신 JSON 을 서버로 전송)

## 최소 구현 순서 (Kotlin)

1. `NotificationListenerService` 등록 후 카카오톡 패키지(`com.kakao.talk`) 알림만 필터.
2. `statusBarNotification.notification` 에서 제목/본문/`RemoteInput` 액션 추출.
3. `/` 로 시작하는 메시지만 `POST /api/commands/execute` 로 전송 (`X-API-Key`).
4. 응답의 `reply` 를 `RemoteInput` + `PendingIntent` 로 답장.
5. `messageId` 로 중복 억제, 실패 시 로컬 큐에 저장 후 재시도.
6. 배터리 최적화 예외 + 포그라운드 서비스로 유지.

답장 액션이 없는 알림은 **응답하지 않는 것이 정상**입니다.
