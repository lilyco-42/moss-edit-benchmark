#!/usr/bin/env bash
set -Eeuo pipefail
# Only the authenticated lightweight UI is exposed. ComfyUI stays loopback.
if [[ -z "${MOSS_WEB_PASSWORD:-}" ]]; then
  echo "MOSS_WEB_PASSWORD is required for the standalone GPU image." >&2
  exit 64
fi
export COMFYUI_BIND=127.0.0.1
export COMFYUI_URL=http://127.0.0.1:8188
export HOST=0.0.0.0
export PORT="${PORT:-7860}"
/app/deployment/run-comfy.sh &
gpu_pid=$!
web_pid=""
cleanup() {
  kill -TERM "$gpu_pid" ${web_pid:+"$web_pid"} 2>/dev/null || true
  wait "$gpu_pid" ${web_pid:+"$web_pid"} 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
python -m deployment.web.app &
web_pid=$!
# Keep the status page available during GPU/model initialization.
wait -n "$gpu_pid" "$web_pid"
