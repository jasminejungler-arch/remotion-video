#!/usr/bin/env bash
# Trigger and download GitHub Cloud renders directly from Termux.
# Usage:
#   ./cloud_render.sh kaz [project_dir] [--release] [--gdrive]
#   ./cloud_render.sh remotion [CompositionId] [--release] [--gdrive]
set -euo pipefail

MODE="${1:-}"
TARGET="${2:-}"
RELEASE="false"
GDRIVE="false"

for arg in "$@"; do
  case "$arg" in
    --release) RELEASE="true" ;;
    --gdrive)  GDRIVE="true" ;;
  esac
done

if ! gh auth status >/dev/null 2>&1; then
  echo "GitHub CLI belum login. Jalankan dulu: gh auth login"
  exit 1
fi

if [[ "$MODE" == "kaz" ]]; then
  PROJECT_DIR="${TARGET:-phoebus-cartel-short}"
  WF="render-kaz-documentary.yml"
  echo ">>> Memicu GitHub Cloud Render (Kaz Documentary: $PROJECT_DIR)..."
  gh workflow run "$WF" \
    -f project_dir="$PROJECT_DIR" \
    -f force_regenerate_vo=true \
    -f publish_release="$RELEASE" \
    -f upload_gdrive="$GDRIVE"
elif [[ "$MODE" == "remotion" ]]; then
  COMP_ID="${TARGET:-RomeEternalEvolution}"
  WF="render-remotion.yml"
  echo ">>> Memicu GitHub Cloud Render (Remotion: $COMP_ID)..."
  gh workflow run "$WF" \
    -f composition_id="$COMP_ID" \
    -f publish_release="$RELEASE" \
    -f upload_gdrive="$GDRIVE"
elif [[ "$MODE" == "bang-motion" ]]; then
  SAMPLES="${TARGET:-all}"
  WF="render-bang-motion.yml"
  echo ">>> Memicu GitHub Cloud Render (Bang Motion: $SAMPLES)..."
  gh workflow run "$WF" \
    -f samples="$SAMPLES" \
    -f fps=30 \
    -f crf=18
else
  echo "Pemakaian:"
  echo "  ./cloud_render.sh kaz [project_dir] [--release] [--gdrive]"
  echo "  ./cloud_render.sh remotion [CompositionId] [--release] [--gdrive]"
  echo "  ./cloud_render.sh bang-motion [all|sample_name]"
  exit 1
fi

sleep 4
RUN_ID=$(gh run list --workflow="$WF" --limit=1 --json databaseId --jq '.[0].databaseId')
echo ">>> Watching GitHub Actions run #$RUN_ID..."
gh run watch "$RUN_ID" --exit-status

OUT_DIR="cloud_downloads/run_${RUN_ID}"
mkdir -p "$OUT_DIR"
echo ">>> Mengunduh hasil render ke $OUT_DIR..."
gh run download "$RUN_ID" -D "$OUT_DIR"
echo ">>> Selesai! File tersedia di:"
find "$OUT_DIR" -type f -exec ls -lh {} +
