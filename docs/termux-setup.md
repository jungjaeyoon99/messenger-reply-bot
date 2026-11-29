# Termux 설치 (공기계)

전제: Android 공기계, Termux 설치, 인터넷 연결.

```bash
# 1) 패키지
pkg update -y && pkg upgrade -y
pkg install -y python git openssl libffi clang rust make

# 2) 프로젝트 받기 (GitHub 저장소 또는 zip 업로드)
git clone <your-repo> class-platform
cd class-platform/server

# 3) 파이썬 환경
python -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -r requirements.txt

# 4) 환경 파일
cp .env.example .env
nano .env      # 아래 값들을 반드시 채우기
```

`.env` 에서 반드시 바꿔야 하는 값:

| 키 | 설명 |
|---|---|
| `API_SHARED_SECRET` | 32자 이상 임의 문자열 (중계 앱과 동일하게 설정) |
| `PLATFORM_FIREBASE_SERVICE_ACCOUNT_PATH` | school-timetable-view 서비스 계정 JSON |
| `SCHEDULER_FIREBASE_SERVICE_ACCOUNT_PATH` | school-scheduler-site 서비스 계정 JSON |
| `COMCIGAN_DEFAULT_SCHOOL_NAME` | 예: `중계중학교` |

서비스 계정 JSON 은 Firebase 콘솔 → 프로젝트 설정 → 서비스 계정 → 새 비공개 키로
받아 Termux 홈에 두고, **저장소에는 절대 커밋하지 마세요.**

```bash
# 5) 실행 테스트
python -c "from app.main import app; print('import ok')"
python tests/test_smoke.py
python run.py       # 127.0.0.1:8000
```

## 백그라운드 유지

```bash
# termux-wake-lock 로 잠자기 방지
pkg install -y termux-api
termux-wake-lock

# 백그라운드 실행 (nohup)
bash scripts/start_server.sh
```

Android 설정에서 **배터리 최적화 예외**로 Termux 를 지정해야 장시간 유지됩니다.

## 재부팅 후 자동 시작 (선택)

Termux:Boot 앱을 설치하고 `~/.termux/boot/start-class-api.sh` 에
`bash ~/class-platform/scripts/start_server.sh` 를 넣습니다.
기기·ROM 에 따라 동작이 다르므로 [unverified.md](unverified.md) 를 참고하세요.

## /update 명령의 동작 범위

`/update` 는 **`pip install -U pycomcigan` 한 가지 작업만** 실행합니다.
임의의 셸 명령을 입력받아 실행하지 않습니다. 업데이트 중에는 잠금으로 중복 실행을 막습니다.
