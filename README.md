# 카카오톡 명령어 기반 학급 자동 응답 시스템 v2

Jaeyun's class platform: KakaoTalk `/명령어` auto-reply on an air-gapped Android
phone (Termux), a Firebase-backed web panel on GitHub Pages, and a school
timetable API built on `pycomcigan`.

- 설계/검토 문서: ChatGPT 세션 <https://chatgpt.com/c/6b0c088b-e62c-83e8-a619-53858680256c> (1단계 검토 + 구현 기준 확정)
- 이 폴더는 그 설계를 실제 파일로 만든 **v2 구현**입니다.

## 구성

```
server/   Termux 에서 도는 FastAPI 서버 (명령어, 시간표 API, 로그, 상태)
web/      GitHub Pages 정적 웹 (스케줄러 / Server Status / 관리자 / 메신저 / Log)
firebase/ RTDB 보안 규칙 초안 2개 (배포 금지 - 병합 후 검토)
docs/     아키텍처, 데이터 구조, API, 설치, 운영, 미검증 항목
android/  알림 중계 앱 계약 + 테스트 스텁
scripts/  Termux 부트스트랩 / 실행 스크립트
```

## 확정된 결정 (2026-11-29, 사용자 선택)

| 항목 | 결정 |
|---|---|
| Firebase 프로젝트 | **두 개를 분리 유지** (앱 인스턴스 2개) |
| 플랫폼 프로젝트 | `school-timetable-view` — roles, restrictions, autoReply, serverLogs, commandSettings, setting, deviceStatus |
| 스케줄러 프로젝트 | `school-scheduler-site` — schedules, SchedulerTS, SchedulerANCM (기존 데이터 그대로) |
| 역할 소스 | `roles/{uid}` **만** 사용 (`admin` / `hrtc` / `cp`) — `TeacherUID` 폴백 없음 |
| 데이터 이동 | 없음. 기존 경로/기존 `deleted` 플래그와 호환 |

## 로컬 확인

```bash
# 서버 (Python 3.11+)
cd server
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # 값 채우기
python tests/test_smoke.py
python run.py
```

`web/` 는 정적 파일이라 `python -m http.server` 같은 로컬 서버로 열어야 합니다
(`file://` 에서는 ES 모듈이 막힙니다).

## 배포 전에 반드시

1. `server/.env` 에 두 프로젝트의 서비스 계정 JSON 경로와 `API_SHARED_SECRET` 을 넣습니다.
2. `web/assets/js/config.js` 의 `apiBase` 를 Cloudflare Tunnel 주소로 바꿉니다.
3. `firebase/*.rules.*.json` 은 **초안**입니다. 지금 쓰는 규칙과 병합한 뒤 콘솔에서 검토·배포하세요.
4. `roles/{uid}` 에 관리자/담임/회장 UID를 등록합니다.

검증한 것과 하지 못한 것은 [docs/verification.md](docs/verification.md) 와
[docs/unverified.md](docs/unverified.md) 에 정리했습니다.
