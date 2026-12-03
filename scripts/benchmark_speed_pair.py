"""Paired warm ComfyUI L4 txt2img benchmark: SFT 30 vs SFT + DMD 8.

Run the masked acceptance workflow once to provision dependencies, weights
and the API graph, then from this checkout run:

    python -m scripts.benchmark_speed_pair --repeats 3

Close other ComfyUI processes first. This script uses 127.0.0.1:8188,
downloads only the pinned DMD LoRA if absent, and does not mount Drive or
start any paid resource. Inspect the saved PNGs separately; this timing
comparison changes adapter, steps and CFG together, not only the adapter.
"""
import argparse
import collections
import hashlib
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import uuid
from pathlib import Path

from scripts import benchmark_community as bench

DMD_REVISION = "f95df83b5e90ae91ea412434b3f9b7f1c8c6314f"
DMD_URL = f"https://huggingface.co/lodestones/MOSS-Image-SFT-8-steps-dmd/resolve/{DMD_REVISION}/lora_latest.safetensors"
DMD_SHA256 = "be82ab2bef78194651815bb6de443cec67553e01c14559f2ad365449445f0452"
DMD_NAME = "bench-dmd.safetensors"
CONTROL = "sft30"
DMD = "dmd8"


def trial_schedule(first_seed, repeats):
    if repeats < 2:
        raise ValueError("At least two repeated pairs are required")
    yield "warmup", 0, first_seed - 1, (CONTROL, DMD)
    for index in range(repeats):
        order = (CONTROL, DMD) if index % 2 == 0 else (DMD, CONTROL)
        yield "measured", index + 1, first_seed + index, order


def make_graph(edit, arm, seed, lora_name):
    if arm == CONTROL:
        graph = bench.txt_graph(edit, steps=30, cfg=3, scene_graph=True)
    elif arm == DMD:
        graph = bench.txt_graph(edit, lora_name, .7, steps=8, cfg=1, scene_graph=True)
    else:
        raise ValueError(f"Unknown arm: {arm}")
    graph["37"]["inputs"]["seed"] = seed
    return graph


def summarize(rows):
    pairs = collections.defaultdict(dict)
    for row in rows:
        if row["phase"] == "measured":
            pair = pairs[row["pair"]]
            if row["arm"] in pair:
                raise ValueError("Duplicated arm")
            pair[row["arm"]] = row

    def metric(key):
        eligible = [(pair[CONTROL][key], pair[DMD][key]) for pair in pairs.values()
                    if set(pair) == {CONTROL, DMD}
                    and all(isinstance(row.get(key), (int, float)) and row[key] > 0
                            for row in pair.values())]
        if not eligible:
            return {"n": 0, "sft30_median": None, "dmd8_median": None,
                    "median_paired_speedup": None}
        return {"n": len(eligible),
                "sft30_median": statistics.median(t[0] for t in eligible),
                "dmd8_median": statistics.median(t[1] for t in eligible),
                "median_paired_speedup": statistics.median(a / b for a, b in eligible)}
    return {k: metric(k) for k in ("server_s", "wall_s")}


def get_adapter(root):
    path = root / "models" / "loras" / DMD_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        temp = path.with_name(path.name + ".part")
        try:
            subprocess.run(["curl", "-fLsS", "--retry", "2", "--max-time", "360",
                            "-o", str(temp), DMD_URL], check=True)
            verify_hash(temp)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    verify_hash(path)
    return path.name


def verify_hash(path):
    with path.open("rb") as handle:
        observed = hashlib.file_digest(handle, "sha256").hexdigest()
    if observed != DMD_SHA256:
        raise ValueError(f"DMD adapter SHA-256 mismatch for {path.name}: {observed}")
    return observed


def lora_warning(log):
    return re.findall(r"(?im)^.*(?:lora key not loaded|lora.*(?:unmatched|mismatch)|"
                      r"could not patch).*?$", log)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=bench.ROOT, help="Prepared ComfyUI checkout")
    cli.add_argument("--graph", type=Path, default=bench.OUT / "moss-edit-workflow-api.json")
    cli.add_argument("--output-parent", type=Path, default=bench.OUT / "speed-pair")
    cli.add_argument("--repeats", type=int, default=3)
    cli.add_argument("--seed", type=int, default=42301)
    args = cli.parse_args(argv)
    if not 2 <= args.repeats <= 10 or not 1 <= args.seed <= 2**64 - args.repeats:
        cli.error("Require 2–10 pairs and a positive seed with uint64 headroom")
    root = args.root.resolve()
    edit = json.loads(args.graph.read_text())
    if not (root / "main.py").is_file():
        cli.error("ComfyUI checkout missing; prepare the baseline first.")
    try:
        bench.request("/system_stats")
    except (OSError, urllib.error.URLError):
        pass
    else:
        cli.error("Port 8188 already serves ComfyUI; close it before isolated timing.")

    lora_name = get_adapter(root)
    run_id = uuid.uuid4().hex[:10]
    dest = args.output_parent.resolve() / run_id
    dest.mkdir(parents=True)
    bench.ROOT, bench.RUN = root, dest
    gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=name,driver_version",
                                   "--format=csv,noheader"], text=True).strip()
    log_path = dest / "comfy.log"
    results_path = dest / "results.json"
    data = {"gpu": gpu, "comfy_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
            "diffusion_model": edit["30"]["inputs"]["unet_name"],
            "text_encoder": edit["33"]["inputs"]["clip_name"],
            "vae": edit["34"]["inputs"]["vae_name"],
            "adapter_url": DMD_URL, "adapter_revision": DMD_REVISION,
            "adapter_sha256": DMD_SHA256, "prompt": bench.PROMPT,
            "negative_prompt": bench.NEGATIVE, "size": [768, 512],
            "sampler": "euler", "scheduler": "simple",
            "arms": {CONTROL: {"steps": 30, "cfg": 3},
                     DMD: {"steps": 8, "cfg": 1, "adapter_strength": .7}},
            "rows": [], "status": "started", "requested_pairs": args.repeats}

    def persist():
        data["summary"] = summarize(data["rows"])
        tmp = results_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(results_path)

    persist()
    with log_path.open("w") as log:
        process = subprocess.Popen([sys.executable, "main.py", "--listen", "127.0.0.1",
                                    "--port", "8188", "--lowvram", "--fp16-unet",
                                    "--fp16-text-enc", "--disable-all-custom-nodes"],
                                   cwd=root, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(70):
                if process.poll() is not None:
                    raise RuntimeError("ComfyUI exited; check comfy.log")
                try:
                    stats = bench.request("/system_stats")
                    if not any(x.get("type") == "cuda" and "L4" in x.get("name", "")
                               for x in stats.get("devices", [])):
                        raise RuntimeError("Expected NVIDIA L4 CUDA in ComfyUI system stats")
                    data["comfy_devices"] = stats["devices"]
                    break
                except (OSError, urllib.error.URLError):
                    time.sleep(2)
            else:
                raise TimeoutError("ComfyUI startup timed out")

            for phase, pair, seed, order in trial_schedule(args.seed, args.repeats):
                for arm in order:
                    label = f"{run_id}-{phase}-{pair}-{arm}"
                    row = bench.run(label, make_graph(edit, arm, seed, lora_name), False)
                    row.update(phase=phase, pair=pair, arm=arm, seed=seed)
                    data["rows"].append(row)
                    persist()
                    print("SPEED_PAIR", json.dumps(row), flush=True)
            data["status"] = "generated"
        except Exception as exc:
            data["status"] = "failed"
            data["error"] = str(exc)
            raise
        finally:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(5)
            warnings = lora_warning(log_path.read_text(errors="replace"))
            data["adapter_load_warning_count"] = len(warnings)
            data["adapter_load_warning_sample"] = warnings[:12]
            if warnings and data["status"] == "generated":
                data["status"] = "adapter_load_warning"
            persist()
    print("SPEED_PAIR_SUMMARY", json.dumps({"results": str(results_path),
                                           "status": data["status"],
                                           "summary": data["summary"]}), flush=True)
    if data["status"] != "generated":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
