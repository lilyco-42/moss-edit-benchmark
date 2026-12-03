import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops


def compare(source, candidate, mask):
    source = source.convert("RGB")
    candidate = candidate.convert("RGB")
    mask = mask.convert("L")
    if source.size != candidate.size or source.size != mask.size:
        raise ValueError("Source, candidate, and mask must have identical dimensions")
    delta = ImageChops.difference(source, candidate)
    r, g, b = delta.split()
    changed = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda p: 255 if p else 0)
    allowed = mask.point(lambda p: 255 if p else 0)
    outside = ImageChops.multiply(changed, ImageChops.invert(allowed)).histogram()[255]
    total = changed.histogram()[255]
    return {
        "width": source.width, "height": source.height,
        "protected_pixels": allowed.histogram()[0],
        "changed_outside_mask": outside, "changed_inside_mask": total - outside,
    }


def protect(source, candidate, mask, resize_candidate=False):
    source = source.convert("RGB")
    candidate = candidate.convert("RGB")
    mask = mask.convert("L")
    if mask.size != source.size:
        raise ValueError("Mask must match original image dimensions")
    if candidate.size != source.size:
        if not resize_candidate:
            raise ValueError("Candidate size mismatch; resize only with explicit opt in")
        candidate = candidate.resize(source.size, Image.Resampling.LANCZOS)
    if not mask.histogram()[0] or not mask.getbbox():
        raise ValueError("Mask must have both protected and editable pixels")
    image = Image.composite(candidate, source, mask)
    stats = compare(source, image, mask)
    if stats["changed_outside_mask"] or not stats["changed_inside_mask"]:
        raise ValueError(f"Image did not meet acceptance gate: {stats}")
    return image, stats


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("source", "candidate", "mask", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--mask-resize-candidate", action="store_true")
    a = p.parse_args()
    with Image.open(a.source) as s, Image.open(a.candidate) as c, Image.open(a.mask) as m:
        result, stats = protect(s, c, m, a.mask_resize_candidate)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    result.save(a.output, format="PNG")
    stats["sha256"] = hashlib.sha256(a.output.read_bytes()).hexdigest()
    print(json.dumps(stats, sort_keys=True))
