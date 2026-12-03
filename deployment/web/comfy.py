"""Private, server-side bridge to ComfyUI; never substitute simulated images."""
from io import BytesIO
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import uuid

from PIL import Image, ImageChops, ImageOps, UnidentifiedImageError


class ComfyError(RuntimeError):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


class Comfy:
    def __init__(self, endpoint):
        self.endpoint = endpoint.rstrip("/")
        parsed = urlsplit(self.endpoint)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise ValueError("Invalid COMFYUI_URL")

    def call(self, route, *, body=None, content_type=None, binary=False):
        req = Request(self.endpoint + route, data=body)
        if content_type:
            req.add_header("Content-Type", content_type)
        try:
            with urlopen(req, timeout=12) as response:
                raw = response.read(48 * 1024 * 1024 + 1)
        except HTTPError as e:
            details = e.read(8000).decode(errors="replace")
            try:
                parsed = json.loads(details)
                errors = [err.get("message", "") + " " + err.get("details", "")
                          for n in parsed.get("node_errors", {}).values()
                          for err in n.get("errors", ())]
                error = parsed.get("error")
                if isinstance(error, dict):
                    errors.append(error.get("message", ""))
                details = "；".join(x for x in errors if x) or details
            except (ValueError, AttributeError, TypeError):
                pass
            raise ComfyError(f"ComfyUI 拒绝请求（HTTP {e.code}）：{details[:450]}", e.code) from e
        except (URLError, TimeoutError, OSError) as e:
            raise ComfyError("无法连接 ComfyUI，请检查 GPU 服务。") from e
        if len(raw) > 48 * 1024 * 1024:
            raise ComfyError("ComfyUI 返回文件过大。")
        if binary:
            return raw
        try:
            return json.loads(raw)
        except ValueError as e:
            raise ComfyError("ComfyUI 返回了无法解析的内容。") from e

    def info(self, name):
        return self.call(f"/object_info/{name}").get(name, {})

    def readiness(self, models):
        d = {"sft30": False, "dmd8": False, "edit": False}
        try:
            labels = (("UNETLoader", "unet_name", models.unet), ("CLIPLoader", "clip_name", models.text),
                      ("VAELoader", "vae_name", models.vae))
            for cls, field, expected in labels:
                choices = self.info(cls).get("input", {}).get("required", {}).get(field, [[]])[0]
                if not isinstance(choices, list) or expected not in choices:
                    return True, d, f"缺少模型：{expected}"
            d["sft30"] = bool(self.info("EmptyFlux2LatentImage"))
            loras = self.info("LoraLoaderModelOnly").get("input", {}).get("required", {}).get("lora_name", [[]])[0]
            d["dmd8"] = d["sft30"] and models.dmd in loras
            d["edit"] = d["sft30"] and models.edit in loras and bool(self.info("TextEncodeMOSSImageEdit"))
            return True, d, None
        except ComfyError as e:
            return False, d, str(e)

    def upload(self, im, name):
        boundary = "moss-" + uuid.uuid4().hex
        start = f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\nContent-Type: image/png\r\n\r\n"
        out = self.call("/upload/image",
                        body=start.encode() + png(im) + f"\r\n--{boundary}--\r\n".encode(),
                        content_type=f"multipart/form-data; boundary={boundary}")
        sub, name = out.get("subfolder", ""), out.get("name")
        if not name:
            raise ComfyError("ComfyUI 没有确认上传成功。")
        return (sub + "/" if sub else "") + name

    def submit(self, graph):
        out = self.call("/prompt", body=json.dumps({"prompt": graph, "client_id": uuid.uuid4().hex}).encode(),
                        content_type="application/json")
        result = out.get("prompt_id")
        if not result:
            raise ComfyError("ComfyUI 没有返回任务编号。")
        return str(uuid.UUID(result))

    def wait(self, job, on_stage):
        deadline = time.monotonic() + 900
        on_stage("GPU 队列 / 推理中")
        while time.monotonic() < deadline:
            item = self.call(f"/history/{job}").get(job)
            if item:
                s = item.get("status", {})
                if s.get("status_str") == "error":
                    for event, payload in s.get("messages", []):
                        if event == "execution_error" and isinstance(payload, dict):
                            raise ComfyError("推理失败：" + str(payload.get("exception_message", ""))[:260])
                    raise ComfyError("推理失败，请查看 GPU 服务日志。")
                images = item.get("outputs", {}).get("9", {}).get("images", [])
                if images:
                    query = {k: images[0][k] for k in ("filename", "subfolder", "type") if k in images[0]}
                    return self.call("/view?" + urlencode(query), binary=True)
                if s.get("completed"):
                    raise ComfyError("GPU 任务结束，但没有生成图片。")
            time.sleep(1)
        raise ComfyError("15 分钟未收到结果；ComfyUI 原任务可能仍在运行。")


def png(image):
    b = BytesIO()
    image.save(b, "PNG")
    return b.getvalue()


def image(data, label):
    try:
        with Image.open(BytesIO(data)) as raw:
            if raw.format not in ("PNG", "JPEG", "WEBP") or getattr(raw, "n_frames", 1) != 1:
                raise ValueError(f"{label}仅支持静态 PNG、JPEG、WebP。")
            if raw.width * raw.height > 16 * 1024**2:
                raise ValueError(f"{label}像素过多。")
            raw.load()
            return ImageOps.exif_transpose(raw).copy()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValueError(f"{label}不是可读取的图片。") from e


def pad(im, width, height):
    out = Image.new(im.mode, (width, height))
    w, h = im.size
    out.paste(im, (0, 0))
    if width > w:
        out.paste(im.crop((w-1, 0, w, h)).resize((width-w, h)), (w, 0))
    if height > h:
        out.paste(out.crop((0, h-1, width, h)).resize((width, height-h)), (0, h))
    return out


def edit_inputs(source, mask):
    # Match editor/export orientation, then pad instead of interpolating original pixels.
    src = source.convert("RGB")
    if src.size != mask.size:
        raise ValueError("遮罩尺寸必须和原图一致。")
    w, h = src.size
    pw, ph = (w+15)//16*16, (h+15)//16*16
    if not (64 <= min(w, h) and max(pw, ph) <= 1280 and pw * ph <= 1024**2):
        raise ValueError("原图短边至少 64，长边不超过 1280，总像素上限为 1048576（按 16 像素补齐后计算）。")
    alpha = mask.convert("RGBA").getchannel("A")
    gray = alpha if alpha.getextrema() != (255, 255) else mask.convert("L")
    lo, hi = gray.getextrema()
    if hi == 0 or lo > 0:
        raise ValueError("遮罩须同时包含黑色保护区和非黑色编辑区。")
    padded_mask = Image.new("L", (pw, ph))
    padded_mask.paste(gray, (0, 0))
    return src, gray, pad(src, pw, ph), padded_mask


def finish_edit(source, mask, generated, expected_size):
    if generated.size != expected_size:
        raise ValueError("GPU 实际输出尺寸和工作流不一致，未进行回拼。")
    rgb = generated.convert("RGB").crop((0, 0, *source.size))
    result = Image.composite(rgb, source, mask)
    none = mask.point(lambda x: 0 if x else 255).convert("RGB")
    if ImageChops.multiply(ImageChops.difference(source, result), none).getbbox():
        raise RuntimeError("验收失败：遮罩外出现像素改动。")
    return result
