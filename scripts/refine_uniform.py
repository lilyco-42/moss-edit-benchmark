"""Create and verify a V7-only uniform pass; the reference is conditioning, never composited."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from scripts.protect import compare, protect

SIZE = (685, 436)
CROP = (432, 176, 628, 435)
INFER_SIZE = (608, 800)
# Avoid the pixels containing hands, cone, jaw, and hair.
POLYGON = [(489, 186), (522, 188), (552, 183), (586, 198), (596, 224),
           (593, 251), (582, 267), (552, 279), (531, 294), (507, 319),
           (484, 318), (465, 299), (475, 268), (478, 241), (482, 213)]
POSITIVE = (
    "Edit only the girl's school uniform inside the masked chest area of the first image. "
    "Use the second reference for the uniform construction only: a dark charcoal fitted school "
    "blazer with separate dark lapels, a crisp white pointed shirt collar beneath, and a "
    "small folded muted burgundy red ribbon centered just below the collar. "
    "No white striped sailor collar and no oversized bow. Match the soft pastel watercolor "
    "and thin colored pencil contours of the first image. Do not change the head, hair, "
    "eyepatch, hands, ice cream, arm pose, left person, or scenery."
)
NEGATIVE = (
    "striped sailor collar, large magenta bow, high saturation, shiny plastic fabric, "
    "photorealistic skin, changed hand, changed ice cream, changed face, hard composite edge"
)


def area_mask():
    core = Image.new("L", SIZE)
    ImageDraw.Draw(core).polygon(POLYGON, fill=255)
    return ImageChops.multiply(core, core.filter(ImageFilter.GaussianBlur(4)))


def check_base(image):
    if image.size != SIZE:
        raise ValueError(f"Expected the 685×436 V7 image, got {image.size}")
    return image.convert("RGB")


def prepare(base, reference, graph, output, seed=42207, denoise=.82):
    base = check_base(base)
    if not .5 <= denoise <= 1:
        raise ValueError("Denoise must be between 0.5 and 1")
    output.mkdir(parents=True, exist_ok=True)
    base.crop(CROP).resize(INFER_SIZE, Image.Resampling.LANCZOS).save(output/"v7-uniform-source.png")
    area_mask().crop(CROP).resize(INFER_SIZE, Image.Resampling.BILINEAR).save(output/"v7-uniform-mask.png")
    ref = reference.convert("RGB")
    w, h = ref.size
    ref = ref.crop((round(.23*w), round(.37*h), round(.67*w), round(.73*h)))
    ref.thumbnail((320, 384), Image.Resampling.LANCZOS)
    ref.save(output/"another-uniform-reference.png")
    for key in ("36", "37", "39", "801", "800", "9"):
        if key not in graph:
            raise ValueError("Expected a previously masked MOSS-Image API graph")
    for key, name in (("812", "v7-uniform-source.png"), ("810", "another-uniform-reference.png")):
        graph[key] = {"class_type": "LoadImage", "inputs": {"image": name}}
    graph["800"]["inputs"]["image"] = "v7-uniform-mask.png"
    graph["801"]["inputs"]["pixels"] = ["812", 0]
    for key, prompt in (("39", POSITIVE), ("36", NEGATIVE)):
        ins = graph[key]["inputs"]
        ins["prompt"] = prompt
        for old in tuple(ins):
            if old == "images" or old.startswith("images."):
                ins.pop(old)
        ins.update({"images.image_0": ["812", 0], "images.image_1": ["810", 0]})
    graph["37"]["inputs"].update(seed=seed, steps=30, denoise=denoise)
    graph["9"]["inputs"]["filename_prefix"] = f"MOSS-v7-uniform-{seed}"
    with (output/"v7-uniform-graph.json").open("w") as handle:
        json.dump(graph, handle, ensure_ascii=False, indent=2)


def finish(base, rendered):
    base = check_base(base)
    plate = base.copy()
    box_size = (CROP[2]-CROP[0], CROP[3]-CROP[1])
    plate.paste(rendered.convert("RGB").resize(box_size, Image.Resampling.LANCZOS), CROP[:2])
    result, stats = protect(base, plate, area_mask())
    assert compare(base, result, area_mask())["changed_outside_mask"] == 0
    return result, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="mode", required=True)
    pre = cmd.add_parser("prepare")
    for k in ("base", "reference", "graph", "output"):
        pre.add_argument(k, type=Path)
    pre.add_argument("--seed", type=int, default=42207)
    pre.add_argument("--denoise", type=float, default=.82)
    post = cmd.add_parser("finish")
    for k in ("base", "rendered", "output"):
        post.add_argument(k, type=Path)
    a = parser.parse_args()
    if a.mode == "prepare":
        with Image.open(a.base) as base, Image.open(a.reference) as ref:
            prepare(base, ref, json.loads(a.graph.read_text()), a.output, a.seed, a.denoise)
    else:
        if a.base.resolve() == a.output.resolve():
            parser.error("Output must not replace V7")
        with Image.open(a.base) as base, Image.open(a.rendered) as raw:
            result, stats = finish(base, raw)
        result.save(a.output, "PNG")
        stats["sha256"] = hashlib.sha256(a.output.read_bytes()).hexdigest()
        print(json.dumps(stats))


if __name__ == "__main__":
    main()
