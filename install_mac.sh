#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v python3.11 >/dev/null 2>&1; then
  echo "python3.11 not found. Install it first:"
  echo "  brew install python@3.11"
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "ffmpeg not found. Install it first:"
  echo "  brew install ffmpeg"
  exit 1
fi

python3.11 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple faster-whisper opencc-python-reimplemented

mkdir -p models

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Edit .env before running authorization."
fi

echo "Mac dependencies installed."
echo "Next:"
echo "  1. Edit .env"
echo "  2. Run: ./.venv/bin/python baidu_auth.py"
echo "  3. Put faster-whisper model files under models/faster-whisper-tiny"
