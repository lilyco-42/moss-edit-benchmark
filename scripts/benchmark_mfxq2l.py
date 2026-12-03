"""Run one paired MOSS-SFT A/B with a locally provided, authorized 2D LoRA."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import benchmark_community as bench


def check_weight(path, expected):
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError("--sha256 must be the planned official file's SHA-256")
    if path.suffix != ".safetensors" or not path.is_file():
        raise ValueError("Provide an authorized local .safetensors file")
    with path.open("rb") as handle:
        count = int.from_bytes(handle.read(8), "little")
        if not 2 <= count <= min(path.stat().st_size - 8, 16_777_216):
            raise ValueError("Invalid safetensors header length")
        header = json.loads(handle.read(count))
        if not isinstance(header, dict) or not any(k != "__metadata__" for k in header):
            raise ValueError("Missing safetensors tensors")
        handle.seek(0)
        if hashlib.file_digest(handle, "sha256").hexdigest() != expected.lower():
            raise ValueError("LoRA SHA-256 mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    check_weight(args.adapter, args.sha256)
    graph = json.loads((bench.OUT / "moss-edit-workflow-api.json").read_text())
    bench.RUN = bench.OUT / ("mfxq2l-" + args.sha256.lower()[:12])
    bench.RUN.mkdir(exist_ok=True)
    dst = bench.ROOT / "models" / "loras" / ("mfxq2l-" + args.sha256.lower()[:12] + ".safetensors")
    if not dst.exists():
        shutil.copyfile(args.adapter, dst)
    check_weight(dst, args.sha256)
    # Keep benchmark scope to one pair, with the same prompt and seed.
    trials = [
        ("text-control", bench.txt_graph(graph)),
        ("text-mfxq2l", bench.txt_graph(graph, dst.name, .65)),
    ]
    output = {"adapter_sha256": args.sha256.lower(), "seed": 42301, "strength": .65, "cases": []}
    with (bench.RUN / "comfy.log").open("w") as log:
        proc = subprocess.Popen(
            [sys.executable, "main.py", "--listen", "127.0.0.1", "--port", "8188",
             "--lowvram", "--fp16-unet", "--fp16-text-enc", "--disable-all-custom-nodes"],
            cwd=bench.ROOT, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(70):
                if proc.poll() is not None:
                    raise RuntimeError("ComfyUI exited; see comfy.log")
                try:
                    bench.request("/system_stats")
                    break
                except OSError:
                    time.sleep(2)
            else:
                raise TimeoutError("ComfyUI startup")
            for label, trial_graph in trials:
                row = bench.run(label, trial_graph, False)
                output["cases"].append(row)
                (bench.RUN / "results.json").write_text(json.dumps(output, indent=2) + "\n")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    main()
