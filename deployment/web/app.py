"""Private MOSS studio: python -m deployment.web.app."""
import base64
import binascii
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hmac
import logging
import os
from pathlib import Path
import secrets
import threading
import time
from urllib.parse import urlsplit
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from PIL import Image

from .comfy import Comfy, ComfyError, edit_inputs, finish_edit, image, pad, png
from .graphs import Models, canvas, edit_graph, text_graph

HERE = Path(__file__).resolve().parent
MAX_FILE = 12 * 2**20
MAX_BODY = MAX_FILE * 3 + 256 * 1024
DEFAULT_NEGATIVE = "worst quality, blurry, bad anatomy, extra fingers, watermark, jpeg artifact"
app = FastAPI(title="MOSS 图像工作台", docs_url=None, redoc_url=None, openapi_url=None)
models = Models.from_environment()
comfy = Comfy(os.getenv("COMFYUI_URL", "http://127.0.0.1:8188"))
workers = ThreadPoolExecutor(max_workers=1, thread_name_prefix="moss-gpu")
lock = threading.Lock()
jobs = {}
logger = logging.getLogger("moss.web")


@dataclass
class Job:
    id: str
    preset: str
    seed: int
    submitted: float
    state: str = "queued"
    stage: str = "等待 GPU"
    completed: float | None = None
    error: str | None = None
    artifact: bytes | Path | None = None
    changed_outside_mask: int | None = None

    def view(self):
        return {"id": self.id, "preset": self.preset, "seed": str(self.seed), "state": self.state,
                "stage": self.stage, "seconds": round((self.completed or time.monotonic()) - self.submitted, 1),
                "error": self.error, "image": f"/api/jobs/{self.id}/image" if self.artifact else None,
                "changed_outside_mask": self.changed_outside_mask}


def stage(job, detail):
    with lock:
        job.stage = detail


def process(job, cfg):
    with lock:
        job.state, job.stage = "running", "准备工作流"
    try:
        prefix = f"moss-web/{job.id}"
        if job.preset == "edit":
            stage(job, "上传原图和遮罩")
            names = [comfy.upload(obj, f"web-{job.id}-{kind}.png") if obj is not None else None
                     for kind, obj in (("source", cfg["padded"]), ("mask", cfg["mask_pad"]),
                                       ("reference", cfg["reference"]))]
            args = (models, cfg["prompt"], cfg["negative"], *names, job.seed, cfg["denoise"], prefix)
            try:
                ident = comfy.submit(edit_graph(*args))
            except ComfyError as e:
                if e.code != 400 or "images" not in str(e).lower():
                    raise
                ident = comfy.submit(edit_graph(*args, nested=True))
        else:
            ident = comfy.submit(text_graph(models, job.preset, cfg["prompt"], cfg["negative"],
                                            cfg["size"], job.seed, prefix))
        rendered = image(comfy.wait(ident, lambda detail: stage(job, detail)), "输出")
        outside = None
        if job.preset == "edit":
            stage(job, "校验遮罩外像素")
            rendered = finish_edit(cfg["source"], cfg["mask"], rendered, cfg["padded"].size)
            outside = 0
        elif rendered.size != cfg["size"]:
            raise ValueError("GPU 实际输出尺寸与请求不一致。")
        artifact = png(rendered)
        output = os.getenv("MOSS_WEB_OUTPUT_DIR")
        if output:
            dest = Path(output)
            dest.mkdir(parents=True, exist_ok=True)
            final = dest / f"moss-{job.id}.png"
            pending = final.with_suffix(".tmp")
            pending.write_bytes(artifact)
            pending.replace(final)
            artifact = final
        with lock:
            job.artifact, job.changed_outside_mask = artifact, outside
            job.state, job.stage, job.completed = "done", "生成完成", time.monotonic()
    except Exception as e:
        with lock:
            job.error = str(e)[:650] if isinstance(e, (ValueError, ComfyError)) else "生成失败，请检查服务日志。"
            job.state, job.stage, job.completed = "error", "运行失败", time.monotonic()
        if not isinstance(e, (ValueError, ComfyError)):
            logger.exception("Error producing job %s", job.id)


def get_job(job_id):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "任务不存在或已过期。")
    return job


async def read_upload(up, label):
    if up is None:
        return None
    try:
        data = await up.read(MAX_FILE + 1)
    finally:
        await up.close()
    if len(data) > MAX_FILE:
        raise ValueError(f"{label}超过 12 MB。")
    return image(data, label)


def valid_auth(header, username, password):
    try:
        scheme, token = header.split(maxsplit=1)
        if scheme.lower() != "basic":
            return False
        user, passwd = base64.b64decode(token, validate=True).split(b":", 1)
        return (hmac.compare_digest(user, username.encode())
                & hmac.compare_digest(passwd, password.encode()))
    except (ValueError, binascii.Error):
        return False


@app.middleware("http")
async def boundaries(request, call_next):
    password = os.getenv("MOSS_WEB_PASSWORD", "")
    if password and request.url.path != "/healthz":
        username = os.getenv("MOSS_WEB_USERNAME", "moss")
        if not valid_auth(request.headers.get("authorization", ""), username, password):
            return JSONResponse({"detail": "需要登录。"}, status_code=401,
                                headers={"WWW-Authenticate": 'Basic realm="MOSS Studio", charset="UTF-8"'})
    if request.method == "POST" and request.url.path == "/api/jobs":
        size = request.headers.get("content-length")
        if not size or not size.isascii() or not size.isdecimal() or len(size) > 10:
            return JSONResponse({"detail": "缺少可验证的上传长度。"}, status_code=411)
        if int(size) > MAX_BODY:
            return JSONResponse({"detail": "上传总大小超过限制。"}, status_code=413)
        if "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "不接受流式上传。"}, status_code=400)
        origin = request.headers.get("origin")
        if origin:
            try:
                parsed = urlsplit(origin)
                hosts_ok = (parsed.scheme in ("http", "https")
                            and parsed.netloc.lower() == request.headers.get("host", "").lower())
            except ValueError:
                hosts_ok = False
            if not hosts_ok and origin != os.getenv("MOSS_WEB_ORIGIN", ""):
                return JSONResponse({"detail": "拒绝跨站提交任务。"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' blob: data:; "
                                                    "frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
    return response


@app.get("/")
def homepage():
    return FileResponse(HERE/"index.html", headers={"Cache-Control": "no-store"})


@app.get("/studio.js")
def js():
    return FileResponse(HERE/"studio.js", media_type="text/javascript")


@app.get("/studio.css")
def css():
    return FileResponse(HERE/"studio.css", media_type="text/css")


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/api/capabilities")
def capabilities():
    connected, presets, error = comfy.readiness(models)
    return {"connected": connected, "presets": presets, "detail": error}


@app.post("/api/jobs", status_code=202)
async def submit(preset: str = Form(...), prompt: str = Form(...), negative: str = Form(""),
                 seed: str = Form(""), size: str = Form("768x512"), denoise: str = Form("0.85"),
                 source: UploadFile | None = File(None), mask: UploadFile | None = File(None),
                 reference: UploadFile | None = File(None)):
    try:
        if preset not in ("sft30", "dmd8", "edit"):
            raise ValueError("选项不存在。")
        prompt = prompt.strip()
        if not prompt or len(prompt) > 4000 or len(negative) > 1600:
            raise ValueError("提示词不能为空、最多 4000 字；负面提示词最多 1600 字。")
        if seed and (not seed.isascii() or not seed.isdecimal() or len(seed) > 20):
            raise ValueError("种子必须是 0 至 2⁶⁴−1 之间的整数。")
        seed_num = int(seed) if seed else secrets.randbits(63)
        if not 0 <= seed_num < 2**64:
            raise ValueError("种子必须是 0 至 2⁶⁴−1 之间的整数。")
        cfg = {"prompt": prompt, "negative": negative.strip() or DEFAULT_NEGATIVE}
        if preset == "edit":
            src, area = await read_upload(source, "原图"), await read_upload(mask, "遮罩")
            if src is None or area is None:
                raise ValueError("局部重绘需要一张原图和一张遮罩。")
            src, area, padded, mask_pad = edit_inputs(src, area)
            ref = await read_upload(reference, "参考图")
            if ref is not None:
                ref = ref.convert("RGB")
                if min(ref.size) < 32:
                    raise ValueError("参考图短边至少 32 像素。")
                ref.thumbnail((512, 512), Image.Resampling.LANCZOS)
                ref = pad(ref, (ref.width+15)//16*16, (ref.height+15)//16*16)
            amount = float(denoise)
            if not .2 <= amount <= 1:
                raise ValueError("重绘强度须在 0.20–1.00。")
            cfg.update(source=src, mask=area, padded=padded, mask_pad=mask_pad, reference=ref, denoise=amount)
        else:
            if any((source, mask, reference)):
                raise ValueError("文生图不接受图片输入；请切换到局部重绘。")
            cfg["size"] = canvas(size)
    except (ValueError, OverflowError) as e:
        raise HTTPException(400, str(e)) from e
    with lock:
        if sum(j.completed is None for j in jobs.values()) >= 3:
            raise HTTPException(429, "已有 3 个任务等待或运行，请稍后。")
        old = [k for k, item in jobs.items() if item.completed is not None]
        for key in old[:-5]:
            del jobs[key]
        job = Job(uuid.uuid4().hex, preset, seed_num, time.monotonic())
        jobs[job.id] = job
        initial = job.view()
    workers.submit(process, job, cfg)
    return initial


@app.get("/api/jobs/{job_id}")
def progress(job_id: str):
    with lock:
        return get_job(job_id).view()


@app.get("/api/jobs/{job_id}/image")
def output(job_id: str, download: bool = False):
    with lock:
        artifact = get_job(job_id).artifact
    if artifact is None:
        raise HTTPException(409, "尚未生成可下载的 PNG。")
    headers = {"Cache-Control": "private, no-store"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="moss-{job_id}.png"'
    if isinstance(artifact, Path):
        return FileResponse(artifact, media_type="image/png", headers=headers)
    return Response(artifact, media_type="image/png", headers=headers)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "7860")))
