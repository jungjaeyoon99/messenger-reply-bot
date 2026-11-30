# 검증 결과

## 한 것

- 서버 전체 import 및 라우트 등록 확인 (FastAPI `app.routes` 26개).
- `server/tests/test_smoke.py` — Firebase 를 스텁으로 바꾼 상태에서 **19개 시나리오 전부 통과**:
  - `/api/health` 200
  - `X-API-Key` 없으면 401
  - `/help` 응답에 명령어 목록 포함
  - `cp` 역할이 관리자 명령(`/status`) 실행 시 `Access Denied`
  - `admin` 역할은 실행 성공
  - 없는 명령어 안내
  - `/스케줄` 이 기존 `schedules` 데이터를 표시하고 soft delete 항목은 제외
  - `/시험범위` 가 가장 가까운 시험과 범위 출력
  - 명령어가 아닌 메시지는 무시(`handled:false`)
  - `/api/teachers/timetable` → 501
  - `/api/schedules` 토큰 없으면 401
  - 일반 사용자 일정 생성 성공 + `authorUid` 저장
  - 다른 사용자의 일정 수정 → 403, admin 수정 → 200
  - 삭제 시 `deleted` + `isDeleted` 동시 기록(soft delete)
  - 복구는 admin 만 가능, 일반 사용자 요청 → 403
- `web/assets/js` 11개 모듈 모두 `node --check` 문법 검사 통과.
- 일정 저장 폴백(2026-11-30): `scheduler.js`·`api.js` 코드를 Firebase 모듈 스텁과
  함께 Node(v20.18.1)에서 실행해 **26개 시나리오 통과** — apiBase 없음→`push`, API 404/405
  →폴백, TypeError(네트워크)→폴백, 403 은 폴백 안 함, `authorUid` 는 스케줄러 uid,
  soft delete 는 `deleted`+`isDeleted` 동시 기록, 복구는 `null` 로 해제, 남의 일정은
  쓰기 전에 거부, 저장 경로 문구 구분. `api.js` 자체도 12개 시나리오 통과
  (404/네트워크 감지, 403 메시지 보존, Bearer 토큰, `hasApiBase` 공백 처리).
- `ui.js` 로직 테스트 10개 통과 (오늘/D-3/D-10/지난 날짜 분류, 이메일 앞 4자리, URL 안전성, 경과 시간 표기).
- 두 Firebase rules 초안의 JSON 유효성.
- pycomcigan 1.4.1 wheel 소스로 실제 생성자/속성 시그니처 확인.

## 하지 못한 것

- 실제 Firebase 서비스 계정으로의 읽기/쓰기 (자격 증명 없음).
- Termux/Android 실기기 실행, Cloudflare Tunnel, 카카오톡 알림.
- 브라우저에서의 UI 실행 (정적 파일이지만 실제 로그인·API 호출은 미검증).
- 폴백 경로의 실제 RTDB 쓰기 (로그인 계정·규칙 배포 후에만 확인 가능).
- Firebase Rules 시뮬레이터 배포 테스트.
