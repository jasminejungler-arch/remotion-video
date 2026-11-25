#!/usr/bin/env bash
set -euo pipefail

echo "=== [1/4] Installing FFmpeg, documentary fonts, and Chromium deps ==="
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
  ffmpeg \
  fonts-freefont-ttf \
  fonts-crosextra-caladea \
  fonts-dejavu-core \
  fonts-liberation \
  libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 \
  libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 \
  libxrandr2 libgbm1 libasound2

echo "=== [2/4] Installing Python dependencies (numpy, pillow, edge-tts) ==="
python3 -m pip install --upgrade pip
python3 -m pip install --no-cache-dir numpy pillow edge-tts

echo "=== [3/4] Installing pnpm, Node packages, and Remotion browser ==="
corepack enable || true
if ! command -v pnpm >/dev/null 2>&1; then
  npm install -g pnpm@10
fi
pnpm install --frozen-lockfile
pnpm exec remotion browser ensure

echo "=== [4/4] Setting script permissions ==="
chmod +x cloud_render.sh || true

echo "=== Codespace ready! ==="
echo "  - Run 'pnpm dev' to open Remotion Studio (port 3000)"
echo "  - Run 'pnpm exec remotion render src/index.ts RomeEternalEvolution out/RomeEternalEvolution.mp4' to render in cloud"
