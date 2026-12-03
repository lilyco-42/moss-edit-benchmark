import html
import json
from pathlib import Path

from PIL import Image, ImageDraw

from scripts.protect import protect

dest = Path("dist")
dest.mkdir(exist_ok=True)
size = (32, 16)
source = Image.new("RGB", size, "#26314b")
candidate = Image.new("RGB", size, "#c9656a")
mask = Image.new("L", size, 0)
ImageDraw.Draw(mask).rectangle((20, 3, 30, 13), fill=255)
out, stats = protect(source, candidate, mask)
stats["sample_type"] = "synthetic CPU test; not a model output"
stats["gpu_ab"] = "pending"
out.save(dest / "synthetic-mask-test.png")
(dest / "acceptance.json").write_text(json.dumps(stats, indent=2) + "\n")
report = Path("docs/comparison.md").read_text()
(dest / "comparison.md").write_text(report)
(dest / "index.html").write_text(
    "<!doctype html><html lang=zh-CN><meta charset=UTF-8><title>MOSS image edit benchmark</title>"
    "<style>body{font:16px system-ui;max-width:85ch;margin:3rem auto;padding:1rem}pre{white-space:pre-wrap}</style>"
    "<h1>MOSS 图生图对比</h1><pre>" + html.escape(report) + "</pre><h2>CI 遮罩验收</h2><pre>"
    + html.escape(json.dumps(stats, indent=2)) + "</pre></html>"
)
