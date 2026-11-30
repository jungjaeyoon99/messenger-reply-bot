# 결정 기록

## 2026-11-29 · 설계 세션 (ChatGPT)

세션: <https://chatgpt.com/c/6b0c088b-e62c-83e8-a619-53858680256c>

1단계 검토(요구사항 분석, 기존 ZIP 분석, 카카오톡 연동 가능성, pycomcigan 범위,
Termux·Cloudflare 구조, RTDB 초안, API 설계, 권한 매트릭스, 7단계 계획)를 받은 뒤,
아래 두 가지를 사용자가 직접 결정했습니다.

## 결정 A — Firebase 프로젝트

**두 프로젝트를 분리 유지한다 (앱 인스턴스 2개).**

- `school-scheduler-site`: 기존 반 데이터(`schedules`, `SchedulerTS`, `SchedulerANCM`).
- `school-timetable-view`: 플랫폼 데이터(`roles`, restrictions, autoReply, serverLogs,
  commandSettings, setting, deviceStatus) + 시간표.
- 데이터 마이그레이션 없음.

영향: 두 프로젝트는 서로의 Security Rules 를 볼 수 없으므로, 다른 사람 일정을
고치는 권한이 필요한 작업은 서버(`/api/schedules`)가 ID 토큰·역할을 검증하고
Admin SDK 로 수행합니다.

## 결정 B — 역할 소스

**`roles/{uid}` 만 사용한다. `TeacherUID/{uid}` 폴백은 두지 않는다.**

- 값: `admin`, `hrtc`, `cp` (일반 사용자는 값 없음).
- 기존 스케줄러 사이트의 `TeacherUID` 체계는 그 사이트에 그대로 남겨 둡니다
  (새 플랫폼은 읽지 않음).

## 그 밖의 확정 사항

- 카카오톡 자동 응답 대상: 일반 단체 채팅방(학급방). 오픈채팅 제외.
- 공기계 기종 미정 → Android 중계 앱은 계약 문서 + 테스트 스텁만 포함.
- 교사별 시간표: pycomcigan 1.4.1 미지원 → `/api/teachers/timetable` 501, 교시별
  담임 교사 이름과 담임 정보만 사용.
- 삭제는 모두 soft delete, `deleted`(기존)와 `isDeleted`(신규)를 함께 기록.

## 결정 C — 일정 저장의 Firebase 폴백 (2026-11-30)

**Termux API 를 1차 경로로 두고, API 에 닿지 못하면 `schedules` 에 직접 쓴다.**

- 트리거: `APP_CONFIG.apiBase` 가 비어 있거나, 요청이 404/405/501 로 끝나거나,
  `fetch` 자체가 실패(TypeError: 네트워크·CORS)할 때. 401/403/400 처럼 서버가
  **답을 한** 경우는 폴백하지 않고 그 오류를 그대로 보여 줍니다.
- 쓰기 방식: `push`(등록) / `update`(수정·soft delete·복구). 기록 형태는
  `SchedulePayload` 와 같습니다(`date`, `content` 필수, `deleted`+`isDeleted` 함께 기록).
- `authorUid` 는 **스케줄러 프로젝트의 uid**(`schedulerAuth.currentUser.uid`)를 씁니다.
  두 프로젝트는 Auth 풀이 달라서 플랫폼 uid 를 넣으면 규칙이 거부합니다.
- 한계: `database.rules.scheduler.json` 은 `authorUid === auth.uid` 만 허용하므로
  폴백은 **내가 만든 일정**만 수정·삭제할 수 있습니다. 서버(Admin SDK)가 만든
  일정은 `authorUid` 가 플랫폼 uid 라 폴백으로는 고칠 수 없고, 다른 사람 일정
  수정·복구는 API 가 있어야 합니다. UI 는 이 경우 규칙 오류 대신 이유를 설명합니다.
- 저장 경로는 폼 아래 상태 문구와 토스트로 알려 줍니다(`✅ Termux API` /
  `⚠️ Firebase 직접 저장`).

## 이 구현에 대해

ChatGPT 세션의 파일 생성 도구 사용량 한도(2026-11-30 20:14 KST 리셋)에 걸려
ZIP 생성이 불가능해, 같은 세션에서 확정한 설계와 파일 목록을 기준으로
이 저장소를 구성했습니다. 서버 코드는 이 환경에서 import/라우트/스모크 테스트로
검증했고, 검증 범위는 [verification.md](verification.md) 에 적었습니다.
