#!/usr/bin/env bash
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
usage() {
  cat <<'USAGE'
Usage: ./deploy.sh [up|config|status|logs|down]
  up      Build and start the GPU container and browser UI (default).
  config  Validate Compose only; no GPU, containers, or model download.
  status  Show container and readiness state.
  logs    Follow bootstrap, GPU and UI logs.
  down    Stop and remove containers, keeping model and output volumes.
Defaults: Web UI 127.0.0.1:7860; ComfyUI 127.0.0.1:8188.
The verified DMD8 adapter is included; use MOSS_WITH_EXTRAS=1 to include Anime LoRA.
Select a model mirror with MOSS_HF_ENDPOINT=https://hf-mirror.com ./deploy.sh.
USAGE
}
action="${1:-up}"
case "$action" in help|--help|-h) usage; exit 0;; esac
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  echo 'Install Docker Engine and Docker Compose with GPU support (Compose v2.30+).' >&2
  exit 69
fi
case "$action" in
  config) docker compose config --quiet ;;
  status) docker compose ps -a ;;
  logs) docker compose logs --tail 100 -f ;;
  down) docker compose down ;;
  up)
    if ! docker info >/dev/null 2>&1; then
      echo 'Docker daemon is unavailable to this user.' >&2
      exit 69
    fi
    if ! command -v nvidia-smi >/dev/null || ! nvidia-smi -L >/dev/null; then
      echo 'No working NVIDIA driver/GPU found on this host. Nothing was started.' >&2
      exit 69
    fi
    if ! docker buildx version >/dev/null 2>&1; then
      echo 'Install the Docker Buildx plugin (docker-buildx-plugin) before building. Nothing was started.' >&2
      exit 69
    fi
    docker compose config --quiet
    echo "Web UI: http://127.0.0.1:${MOSS_WEB_PORT:-7860}"
    echo "ComfyUI: http://127.0.0.1:${MOSS_COMFY_PORT:-8188}"
    echo 'First launch verifies/downloads approximately 14.5 GB of model weights. See ./deploy.sh logs.'
    docker compose up -d --build
    docker compose ps -a
    ;;
  *) usage >&2; exit 64 ;;
esac
