#!/usr/bin/env bash
set -Eeuo pipefail
data="${MOSS_DATA_DIR:-/data}"
python /app/deployment/bootstrap.py --data "$data"
exec python /opt/ComfyUI/main.py --base-directory "$data" \
  --listen "${COMFYUI_BIND:-0.0.0.0}" --port 8188 \
  --lowvram --fp16-unet --fp16-text-enc --disable-all-custom-nodes "$@"
