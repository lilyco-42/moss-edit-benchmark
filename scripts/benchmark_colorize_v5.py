#!/usr/bin/env python3
"""Run sorryhyun's official v5 manga colorization CLI recipe in a Colab GPU session."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic
from urllib.request import urlopen

AUTHOR_REPO = "https://github.com/sorryhyun/anima_lora.git"
AUTHOR_REV = "03b6fda93b3ae692937de26b9b798762ceeee94a"
LORA_REPO = "sorryhyun/MOSS-I2I-LORAs"
LORA_REV = "619d1aa6bbc225204889ae188fbd74483d0ab827"
LORA_FILE = "moss_colorize_v5.safetensors"
LORA_SHA = "98b12ac5abc4df97b002ed1107ec3db6a3c216db83823d6561fed21e56ecc09b"
LORA_SIZE = 148_721_912
BASE_REPO = "OpenMOSS-Team/MOSS-Image-Base"
BASE_REV = "85975793d8b3d432f1b6e27f352abaa4c2a4c0d3"
SEED = 42107
SIZE = 768
STEPS = 30


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while data := f.read(1024 * 1024):
            h.update(data)
    return h.hexdigest()


def fixture(root):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (SIZE, SIZE), "white")
    d = ImageDraw.Draw(im)
    ink = "#171717"
    bold = 5
    d.rectangle((25, 25, 743, 743), outline=ink, width=3)
    d.line([(28, 510), (148, 445), (250, 494)], fill=ink, width=3, joint="curve")
    d.line([(538, 494), (646, 451), (744, 481)], fill=ink, width=3, joint="curve")
    d.arc((70, 99, 152, 180), 0, 280, fill=ink, width=3)
    # Closed B&W contours, reserved regions for named character colors.
    d.polygon([(253, 431), (217, 488), (192, 686), (570, 686), (545, 482),
               (506, 428), (436, 405), (329, 404)], fill="white")
    d.line([(253, 431), (217, 488), (192, 686), (570, 686), (545, 482),
            (506, 428), (436, 405), (329, 404), (253, 431)], fill=ink, width=bold, joint="curve")
    d.ellipse((266, 115, 500, 408), fill="white", outline=ink, width=bold)
    d.polygon([(258, 303), (242, 273), (246, 208), (276, 152), (327, 112),
               (385, 101), (437, 117), (482, 150), (518, 208), (526, 276), (503, 322),
               (475, 249), (447, 224), (416, 214), (388, 231), (343, 234), (313, 269),
               (289, 324)], fill="white", outline=ink, width=bold)
    for x in (330, 427):
        d.ellipse((x-12, 277, x+12, 298), outline=ink, width=3)
        d.ellipse((x-2, 280, x+4, 293), fill=ink)
    d.arc((364, 325, 405, 360), 0, 82, fill=ink, width=3)
    d.polygon([(284, 412), (315, 383), (384, 400), (457, 382), (487, 421),
               (449, 459), (430, 447), (446, 566), (387, 544), (371, 457), (337, 455)],
              fill="white", outline=ink, width=bold)
    d.line([(301, 497), (282, 685)], fill=ink, width=3)
    d.line([(471, 492), (494, 685)], fill=ink, width=3)
    for x in (72, 114, 670, 691, 704):
        d.line([(x-9, 588), (x, 602), (x+8, 582)], fill=ink, width=2, joint="curve")
    p = root / "synthetic-manga-lineart.png"
    im.save(p)
    caption = {
        "summary": {"caption": "comic"},
        "items": [{"label": "character", "caption": "black hair, red scarf, navy blue jacket",
                   "bbox": [-285, -192, 302, 186]}],
        "bbox_coord_space": "abs_centralized",
        "bbox_format": "yxyx",
    }
    p.with_suffix(".txt").write_text(json.dumps(caption, separators=(",", ":")), encoding="utf-8")
    return p, caption


def fetch_adapter(dest):
    if dest.is_file() and dest.stat().st_size == LORA_SIZE and digest(dest) == LORA_SHA:
        return
    url = f"https://huggingface.co/{LORA_REPO}/resolve/{LORA_REV}/colorize/{LORA_FILE}"
    tmp = dest.with_suffix(".part")
    with urlopen(url, timeout=75) as response, tmp.open("wb") as out:
        shutil.copyfileobj(response, out, length=1024 * 1024)
    if tmp.stat().st_size != LORA_SIZE or digest(tmp) != LORA_SHA:
        raise RuntimeError("Pinned colorize v5 adapter size or SHA-256 did not match")
    tmp.replace(dest)


def validate_fixture_image(path):
    from PIL import Image

    with Image.open(path) as img:
        img.verify()
    with Image.open(path) as img:
        rgb = img.convert("RGB")
        mask = {
            "hair": (365, 158),
            "scarf": (376, 426),
            "jacket": (310, 545),
        }
        if rgb.size != (SIZE, SIZE):
            raise RuntimeError(f"Unexpected colorization dimensions {rgb.size}")
        return {k: list(rgb.getpixel(xy)) for k, xy in mask.items()}


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default="/content/moss-colorize-v5",
                   help="Isolated working directory; reruns reuse pinned files")
    p.add_argument("--prepare-only", action="store_true", help="Only write the original synthetic input/prompt")
    p.add_argument("--gpu-min-mib", type=int, default=16_000)
    p.add_argument("--disk-min-gib", type=int, default=58)
    args = p.parse_args()

    root = Path(args.root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    result_dir = root / "result"
    result_dir.mkdir(exist_ok=True)
    log = root / "colorize_v5.log"
    started = monotonic()
    events = []
    env = dict(os.environ)
    # Do not forward Hugging Face credentials, browser state, or existing Python paths.
    for key in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACE_TOKEN", "PYTHONPATH",
                "HF_HUB_CACHE", "HF_TOKEN_PATH", "HF_ENDPOINT", "UV_PROJECT_ENVIRONMENT",
                "UV_INDEX", "UV_EXTRA_INDEX_URL", "GIT_CONFIG_GLOBAL", "HUGGINGFACE_HUB_CACHE",
                "GH_TOKEN", "GITHUB_TOKEN", "HUGGINGFACE_API_KEY", "LD_PRELOAD"):
        env.pop(key, None)
    env.update({"HF_HOME": str(root / "hf"), "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
                "UV_CACHE_DIR": str(root / "uv-cache"), "PYTHONNOUSERSITE": "1",
                "PYTHONUNBUFFERED": "1", "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "ANIMA_MOSS_MODEL_DIR": str(root / "anima_lora" / "models" / "moss_image")})

    manifest = {
        "status": "not_started", "runner_started_utc": timestamp(),
        "repository": AUTHOR_REPO, "author_revision": AUTHOR_REV,
        "base_repository": BASE_REPO, "required_base_revision": BASE_REV,
        "adapter": {"repo": LORA_REPO, "revision": LORA_REV, "sha256": LORA_SHA, "bytes": LORA_SIZE},
        "run": {"seed": SEED, "steps": STEPS, "width": SIZE, "height": SIZE, "cfg": 3,
                "sampler": "er_sde", "uncond_skip": "22", "text_encoder": "int8",
                "reference_scale": 1, "reference_vision": False, "spectrum": True,
                "prompt_tail": "off", "compile": False},
        "stages": events,
    }

    def journal(status, **fields):
        manifest.update(status=status, last_update_utc=timestamp(),
                        total_seconds=round(monotonic()-started, 3), **fields)
        tmp = root / ".colorize-manifest.tmp"
        tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(root / "colorize-manifest.json")

    def stage(name, fn):
        t = monotonic()
        event = {"stage": name, "started_utc": timestamp(), "status": "running"}
        events.append(event)
        print(f"COLORIZE_V5_STAGE {name} START", flush=True)
        journal("running")
        try:
            obj = fn()
        except BaseException as e:
            event.update(status="failed", ended_utc=timestamp(), seconds=round(monotonic()-t, 3))
            journal("failed", error=f"{type(e).__name__}: {e}")
            print(f"COLORIZE_V5_FAILED {name}: {type(e).__name__}: {e}", flush=True)
            raise
        event.update(status="completed", ended_utc=timestamp(), seconds=round(monotonic()-t, 3))
        journal("running")
        print(f"COLORIZE_V5_STAGE {name} DONE {event['seconds']:.3f}s", flush=True)
        return obj

    def execute(argv, cwd=None, limit=None, overrides=None):
        with log.open("a", encoding="utf-8") as sink:
            sink.write(f"\n{timestamp()} EXEC {argv!r}\n")
            sink.flush()
            try:
                subprocess.run(argv, cwd=cwd, env={**env, **(overrides or {})}, check=True,
                               timeout=limit, stdout=sink, stderr=subprocess.STDOUT)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
                detail = log.read_text(encoding="utf-8", errors="replace")[-2600:]
                raise RuntimeError(f"{e}; last log lines:\n{detail}") from e

    def probe():
        if not shutil.which("nvidia-smi"):
            raise RuntimeError("NVIDIA GPU runtime unavailable. Select an existing Colab GPU without buying credits.")
        info = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.free,driver_version", "--format=csv,noheader,nounits"],
            text=True, env=env, timeout=12).splitlines()
        if not info:
            raise RuntimeError("nvidia-smi returned no GPU")
        name, free, driver = [s.strip() for s in info[0].split(",")]
        if int(free) < args.gpu_min_mib:
            raise RuntimeError(f"{name} has only {free} MiB free; need {args.gpu_min_mib} MiB")
        cap = shutil.disk_usage(root).free / 2**30
        if cap < args.disk_min_gib and not (root/"weights.ready").is_file():
            raise RuntimeError(f"Only {cap:.1f} GiB free; an isolated cold install needs {args.disk_min_gib} GiB")
        manifest["gpu"] = {"name": name, "free_mib": int(free), "driver": driver, "free_gib": round(cap, 2)}

    img, caption = stage("synthetic_fixture", lambda: fixture(root))
    manifest["fixture"] = {"path": str(img), "sha256": digest(img), "caption": caption}
    if args.prepare_only:
        journal("fixture_ready")
        return
    stage("gpu_and_disk", probe)

    checkout = root / "anima_lora"
    def source():
        if not (checkout / ".git").exists():
            checkout.mkdir(exist_ok=True)
            execute(["git", "init", "-q", str(checkout)], limit=60)
            execute(["git", "-C", str(checkout), "remote", "add", "origin", AUTHOR_REPO], limit=60)
            execute(["git", "-C", str(checkout), "fetch", "--depth", "1", "origin", AUTHOR_REV], limit=180)
            execute(["git", "-C", str(checkout), "checkout", "--detach", "-q", "FETCH_HEAD"], limit=60)
        head = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
        if head != AUTHOR_REV:
            raise RuntimeError(f"Existing source is {head}, expected {AUTHOR_REV}")

    stage("pinned_author_source", source)
    tools_dir = root/"bootstrap"
    def deps():
        uv = tools_dir/"uv"
        if not uv.is_file():
            execute([sys.executable, "-m", "pip", "install", "--target", str(tools_dir/"site"),
                     "--disable-pip-version-check", "uv==0.9.13"], limit=180)
            src = tools_dir/"site"/"bin"/"uv"
            if not src.is_file():
                raise RuntimeError("Pinned uv bootstrap package did not provide its executable")
            shutil.copy2(src, uv)
        execute([str(uv), "sync", "--locked", "--no-group", "dev"], cwd=checkout, limit=1800)
        python = checkout/".venv"/"bin"/"python"
        if not python.is_file():
            raise RuntimeError("The author venv was not created")
        execute([str(python), "-c", "import torch; assert torch.cuda.is_available(), 'CUDA unavailable in isolated venv'"],
                cwd=checkout, limit=90)
        return python

    py = stage("isolated_author_environment", deps)
    adapter = root/LORA_FILE
    stage("pinned_v5_adapter", lambda: fetch_adapter(adapter))

    def weights():
        models_here = checkout/"models"/"moss_image"/"MOSS-Image-Base"
        stamp = root/"base.snapshot-ready"
        if not stamp.is_file() or stamp.read_text().strip() != BASE_REV or not (models_here/"model_index.json").is_file():
            execute([str(py), "-c",
                     "from huggingface_hub import snapshot_download; import sys;"
                     "snapshot_download(repo_id=sys.argv[1], revision=sys.argv[2],"
                     " local_dir=sys.argv[3], token=False, max_workers=4)",
                     BASE_REPO, BASE_REV, str(models_here)], cwd=checkout, limit=2400)
        if not (models_here/"model_index.json").is_file():
            raise RuntimeError("Pinned Base weights lack model_index.json; no unpinned fallback")
        stamp.write_text(BASE_REV + "\n", encoding="utf-8")
        execute([str(py), "tasks.py", "download-model", "moss-te-int8", "moss-dit-int8"],
                cwd=checkout, limit=1800)
        (root/"weights.ready").write_text(BASE_REV + "\n", encoding="utf-8")

    stage("model_weights", weights)
    output = result_dir / "author_output"
    if output.exists() and any(output.iterdir()):
        raise RuntimeError(f"Refusing to mix previous render files: {output}; choose a clean --root.")
    output.mkdir(exist_ok=True)
    conf = checkout/"configs"/"moss"/"i2i"/"colorize"/"generate.toml"
    caption_key = json.dumps(caption, separators=(",", ":"))

    def render():
        execute([str(py), "-m", "scripts.moss.generate", "--config", str(conf),
                 "--model", "base", "--lora", str(adapter), "--ref_image", str(img),
                 "--prompt", caption_key, "--prompt_format", "text", "--width", str(SIZE),
                 "--height", str(SIZE), "--steps", str(STEPS), "--seeds", str(SEED),
                 "--negative_prompt", "worst quality, greyscale, blurry, jpeg artifact",
                 "--cfg", "3", "--sampler", "er_sde", "--uncond_skip", "22", "--no-compile",
                 "--out_dir", str(output)],
                cwd=checkout, limit=1200)
        files = sorted(path for path in output.rglob("*") if path.is_file()
                       and path.suffix.lower() in (".png", ".webp", ".jpg", ".jpeg"))
        if len(files) != 1:
            raise RuntimeError(f"Expected one authored render, found {[str(p) for p in files]}")
        return files[0]

    authored = stage("author_reference_latent_inference", render)
    def verify():
        from PIL import Image

        points = validate_fixture_image(authored)
        artifact = result_dir/"sorryhyun-moss-colorize-v5.png"
        if authored.suffix.lower() == ".png":
            shutil.copyfile(authored, artifact)
        else:
            with Image.open(authored) as im:
                im.convert("RGB").save(artifact, format="PNG")
        return {"path": str(artifact), "sha256": digest(artifact), "bytes": artifact.stat().st_size,
                "author_output": str(authored), "author_output_sha256": digest(authored),
                "pixel_probes_rgb": points}
    final = stage("verify_and_preserve_output", verify)
    journal("completed", output=final, runner_finished_utc=timestamp())
    print("COLORIZE_V5_RESULT " + json.dumps(final), flush=True)


if __name__ == "__main__":
    cli()
