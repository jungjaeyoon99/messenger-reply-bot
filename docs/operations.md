# 운영

## 매일

- Server Status 탭에서 `Healthy` 인지 확인 (15초 자동 갱신).
- `No Connection` 이면: 공기계 전원/네트워크 → Termux 프로세스 → tunnel 순으로 확인.

## 로그

- 명령어 실행 로그: `serverLogs/{logId}` (platform 프로젝트) → Log 탭.
- 업로드 실패 시 로컬 SQLite 대기열(`LOCAL_QUEUE_DB`)에 쌓이고,
  다음 하트비트/`/api/internal/logs/flush` 때 재전송됩니다.
- stdout/stderr 는 각각 최대 `COMMAND_LOG_*_MAX_CHARS` 까지만 저장합니다.
- 비밀번호·토큰·API 키는 기록하지 않습니다(`logging_service._scrub`).

## 백업

- RTDB: Firebase 콘솔 → Realtime Database → 내보내기(JSON) 를 주 1회.
- `schedules`, `SchedulerTS` 는 특히 소중합니다(반 전체의 숙제/시험범위).

## 장애 대응

| 증상 | 확인 |
|---|---|
| `No Connection` | 공기계 잠자기, 터널 종료, 배터리 최적화 |
| `Bad` | Firebase 서비스 계정 만료/경로 오류, 인터넷 |
| `Slow` | 컴시간 응답 지연, CPU 부하(loadAvg1) |
| 명령이 응답 없음 | 채팅방이 `allowedChats` 에 있는지, `excludedDates` 인지 |
| 관리자 명령 거부 | `roles/{uid}` 값, `senderUid` 전달 여부(중계 앱) |

## 버전 업데이트

- 코드: git pull 후 `scripts/start_server.sh` 재실행.
- pycomcigan: 카카오톡 `/update` (관리자) 또는 `pip install -U pycomcigan`.
