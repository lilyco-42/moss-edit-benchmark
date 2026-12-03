import argparse
import copy
import json
from pathlib import Path


def patch(graph, denoise=0.72):
    if not 0 < denoise <= 1:
        raise ValueError("denoise must be greater than 0 and no greater than 1")
    graph = copy.deepcopy(graph)
    wanted = {"8": "LoadImage", "29": "ImageScaleToTotalPixels", "31": "LoraLoaderModelOnly",
              "34": "VAELoader", "36": "TextEncodeMOSSImageEdit", "37": "KSampler",
              "39": "TextEncodeMOSSImageEdit"}
    if any(graph.get(k, {}).get("class_type") != v for k, v in wanted.items()):
        raise ValueError("Expected the original flat ComfyUI MOSS Image Edit API graph")
    for key in ("800", "801", "802"):
        if key in graph:
            raise ValueError("Mask node ID collision")
    graph["8"]["inputs"]["image"] = "source.png"
    for key in ("36", "39"):
        node = graph[key]["inputs"]
        if node.get("edit_format") != "Moss-Image-Edit":
            raise ValueError("Editing LoRA must keep its Moss-Image-Edit format")
        if "images.image_0" in node:
            node["images.image_0"] = ["8", 0]
        elif isinstance(node.get("images"), dict) and "image_0" in node["images"]:
            node["images"]["image_0"] = ["8", 0]
        else:
            raise ValueError("Expected a source image input in both edit conditions")
    graph["800"] = {"class_type": "LoadImageMask", "inputs": {"image": "mask.png", "channel": "red"}}
    graph["801"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["8", 0], "vae": ["34", 0]}}
    graph["802"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["801", 0], "mask": ["800", 0]}}
    graph["37"]["inputs"].update(latent_image=["802", 0], denoise=denoise)
    return graph


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--denoise", type=float, default=0.72)
    args = parser.parse_args()
    args.output.write_text(json.dumps(patch(json.loads(args.input.read_text()), args.denoise), indent=2) + "\n")
