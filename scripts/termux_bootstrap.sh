#!/data/data/com.termux/files/usr/bin/bash
# One-time Termux setup for the class automation API.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> installing packages"
pkg update -y
pkg install -y python git openssl libffi clang rust make termux-api

echo "==> creating virtualenv"
cd "$PROJECT_DIR/server"
python -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate
pip install -U pip
pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "==> .env created - fill in API_SHARED_SECRET and the service account paths"
fi

echo "==> smoke test"
python tests/test_smoke.py

echo "==> done. start with: bash scripts/start_server.sh"
