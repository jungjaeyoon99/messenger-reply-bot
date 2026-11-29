#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
PID_FILE="${HOME}/.class-auto-reply/server.pid"
if [ -f "$PID_FILE" ]; then
  PID="$(cat "$PID_FILE")"
  if kill -0 "$PID" 2>/dev/null; then
    kill "$PID"
    echo "stopped pid $PID"
  fi
  rm -f "$PID_FILE"
else
  echo "no pid file"
fi
