"""Validate NVIDIA CUDA and stage the pinned OpenMOSS weight cache."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

CORE_REV = "2929efe3cdd506c0a430bcfca70a9a8d805cc095"
HF_ORIGIN = "https://huggingface.co"
CORE_BASE = f"{HF_ORIGIN}/Comfy-Org/MOSS-Image/resolve/{CORE_REV}"
CORE = (
    ("diffusion_models/moss_image_sft_int8_convrot.safetensors", 5413698958,
     "b4d1475bc7eeffd7b809e82ea13a1fba1fb85c4e18365af3813722faa5c0fe4f"),
    ("text_encoders/qwen3.5_9b_w4a8_gptq.safetensors", 7343591088,
     "4cc6a1543ad2061806da46f35f90cadb4801dcba246c44782cf42ec0feb6407c"),
    ("vae/flux2-vae_small.safetensors", 249521340,
     "d8d52ba036475f5fb07c8b435e176d3d97ebfa82f0d1a1c317f9cc1e25bd013b"),
    ("loras/moss_image_edit_lora_rank_64_bf16.safetensors", 297382216,
     "17a48b8c605dcffdedb92a2b887d18cf316505be90802717669fb6556098dcdf"),
)
EXTRAS = (
    ("loras/bench-dmd.safetensors", 1189176800,
     "be82ab2bef78194651815bb6de443cec67553e01c14559f2ad365449445f0452",
     "https://huggingface.co/lodestones/MOSS-Image-SFT-8-steps-dmd/resolve/f95df83b5e90ae91ea412434b3f9b7f1c8c6314f/lora_latest.safetensors"),
    ("loras/bench-anime.safetensors", 74379584,
     "6661f88183757c7be9044578d3907335d6abe83a736995bd502b78db2c5b83cf",
     "https://huggingface.co/axiomofmind/Moss-image-anime-lora/resolve/38fa56fa567b70412828ac67c050a4c2c1a5c40a/MOSS-Image-Anime-LoRA-ComfyUI.safetensors"),
)


def validate_endpoint(value):
    """Accept only an HTTPS host (no credentials, query, or redirects in config)."""
    if any(ch.isspace() for ch in value) or "\\" in value:
        raise ValueError("Invalid MOSS_HF_ENDPOINT")
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment or parsed.netloc.endswith(":")):
        raise ValueError("MOSS_HF_ENDPOINT must be an HTTPS origin, e.g. https://hf-mirror.com")
    parsed.port  # validate explicit ports
    return f"https://{parsed.netloc}"


def manifest(extras=False, endpoint=HF_ORIGIN):
    endpoint = validate_endpoint(endpoint)
    core = [(name, size, digest, f"{CORE_BASE}/{name}") for name, size, digest in CORE]
    entries = core + [EXTRAS[0]] + ([EXTRAS[1]] if extras else [])
    return [(name, size, digest, endpoint + url.removeprefix(HF_ORIGIN))
            for name, size, digest, url in entries]


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verified(path, size, digest):
    return path.is_file() and (size is None or path.stat().st_size == size) and sha256(path) == digest


def stage(models, entry, offline=False):
    name, size, digest, url = entry
    target = models / name
    if verified(target, size, digest):
        print(f"Verified cache: {name}", flush=True)
        return
    if offline:
        raise RuntimeError(f"Offline cache is missing or invalid: {name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    if partial.exists() and not verified(partial, size, digest):
        partial.unlink()
    if not partial.is_file():
        print(f"Downloading: {name}", flush=True)
        subprocess.run(["curl", "--disable", "-fL", "--proto", "=https", "--proto-redir", "=https",
                        "--no-progress-meter", "--retry", "3",
                        "--connect-timeout", "25", "--max-time", "5400", "--output", str(partial),
                        url], check=True)
    if not verified(partial, size, digest):
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded weight failed size or SHA-256 check: {name}")
    partial.replace(target)
    print(f"Verified download: {name}", flush=True)


def cuda():
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable inside the container. Check NVIDIA drivers and NVIDIA Container Toolkit/GPU assignment.")
    info = torch.cuda.get_device_properties(0)
    print(f"CUDA: {info.name}, {info.total_memory / 2**30:.1f} GiB, PyTorch {torch.__version__}", flush=True)
    if info.total_memory < 12 * 2**30:
        print("Warning: this MOSS pipeline was validated only on L4 24 GB; smaller GPUs may run out of memory.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(os.getenv("MOSS_DATA_DIR", "/data")))
    parser.add_argument("--manifest", action="store_true", help="Print metadata; no download or GPU check")
    parser.add_argument("--check-cache", action="store_true", help="Verify weights without GPU or downloads")
    parser.add_argument("--skip-cuda", action="store_true", help="Stage weights without checking GPU")
    args = parser.parse_args()
    extras = os.environ.get("MOSS_WITH_EXTRAS", "0") == "1"
    endpoint = os.environ.get("MOSS_HF_ENDPOINT") or os.environ.get("HF_ENDPOINT") or HF_ORIGIN
    entries = manifest(extras, endpoint)
    if args.manifest:
        print(json.dumps([dict(filename=n, size=s, sha256=d, url=u) for n, s, d, u in entries], indent=2))
        return 0
    if not (args.check_cache or args.skip_cuda):
        cuda()
    offline = args.check_cache or os.environ.get("MOSS_OFFLINE", "0") == "1"
    if not offline:
        print(f"Model source: {validate_endpoint(endpoint)}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for future in [pool.submit(stage, args.data / "models", entry, offline) for entry in entries]:
            future.result()
    if not args.check_cache:
        for name in ("input", "output", "user", "temp"):
            (args.data / name).mkdir(parents=True, exist_ok=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, ImportError, OSError, subprocess.SubprocessError) as error:
        print(f"MOSS startup: {error}", file=sys.stderr, flush=True)
        sys.exit(1)
