# syntax=docker/dockerfile:1
FROM pytorch/pytorch:2.14.1-cuda13.0-cudnn9-runtime@sha256:3c0b174a1339193a5bcc4b37d737c9f5ca3c4782a2293d3888e4271367eddf44 AS gpu-base
ARG COMFYUI_REV=9e7bef501473f86a55fa6a2a6b8eb651e0f1ceac
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 MOSS_DATA_DIR=/data
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git libgl1 libglib2.0-0 tini \
    && rm -rf /var/lib/apt/lists/* \
    && git init /opt/ComfyUI \
    && git -C /opt/ComfyUI fetch --depth 1 https://github.com/Comfy-Org/ComfyUI.git "$COMFYUI_REV" \
    && git -C /opt/ComfyUI checkout --detach FETCH_HEAD \
    && test "$(git -C /opt/ComfyUI rev-parse HEAD)" = "$COMFYUI_REV" \
    && pip install --no-cache-dir -r /opt/ComfyUI/requirements.txt \
    && useradd -m -u 10001 -s /bin/bash moss \
    && install -d -o moss -g moss /data /web-output \
    && chown -R moss:moss /opt/ComfyUI
WORKDIR /app

FROM gpu-base AS comfyui
COPY deployment/bootstrap.py deployment/run-comfy.sh /app/deployment/
RUN chmod 755 /app/deployment/run-comfy.sh
USER moss
EXPOSE 8188
ENTRYPOINT ["tini", "--", "/app/deployment/run-comfy.sh"]

FROM python:3.12-slim AS webui
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 HOST=0.0.0.0 PORT=7860
RUN useradd -m -u 10001 -s /usr/sbin/nologin moss && install -d -o moss -g moss /web-output
WORKDIR /app
COPY deployment/web/requirements.txt /app/deployment/web/requirements.txt
RUN pip install --no-cache-dir -r /app/deployment/web/requirements.txt
COPY deployment/web /app/deployment/web
COPY scripts /app/scripts
USER moss
EXPOSE 7860
CMD ["python", "-m", "deployment.web.app"]

FROM gpu-base AS standalone
COPY --from=comfyui /app/deployment/bootstrap.py /app/deployment/run-comfy.sh /app/deployment/
ENV MOSS_WEB_OUTPUT_DIR=/data/web-output PORT=7860
COPY deployment/web/requirements.txt /app/deployment/web/requirements.txt
RUN pip install --no-cache-dir -r /app/deployment/web/requirements.txt
COPY deployment/web /app/deployment/web
COPY scripts /app/scripts
COPY deployment/run-standalone.sh /app/deployment/run-standalone.sh
RUN chmod 755 /app/deployment/run-standalone.sh
USER moss
EXPOSE 7860
ENTRYPOINT ["tini", "--", "/app/deployment/run-standalone.sh"]
