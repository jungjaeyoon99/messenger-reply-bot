#!/data/data/com.termux/files/usr/bin/bash
# Start the class automation API in the background (Termux).
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVER_DIR="$PROJECT_DIR/server"
LOG_FILE="${HOME}/.class-auto-reply/server.log"

mkdir -p "$(dirname "$LOG_FILE")"

if [ -f "${HOME}/.class-auto-reply/server.pid" ]; then
  OLD_PID="$(cat "${HOME}/.class-auto-reply/server.pid")"
  if kill -0 "$OLD_PID" 2>/dev/null; then
    echo "already running (pid $OLD_PID)"
    exit 0
  fi
fi

cd "$SERVER_DIR"
if [ -d .venv ]; then
  # shellcheck disable=SC1091
  . .venv/bin/activate
fi

nohup python run.py >>"$LOG_FILE" 2>&1 &
echo $! > "${HOME}/.class-auto-reply/server.pid"
echo "started pid $(cat "${HOME}/.class-auto-reply/server.pid") (log: $LOG_FILE)"
