import html
import json
import shutil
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
assets_dir = dest / "assets"
assets_dir.mkdir(exist_ok=True)
figures = []
for name, label in (
    ("gpt-image-baseline.jpg", "GPT Image — 成图缩小预览"),
    ("moss-colab-screenshot.jpg", "MOSS-Image — Colab 截图，不是原 PNG"),
):
    src = Path("assets") / name
    with Image.open(src) as sample:
        sample.verify()
    shutil.copyfile(src, assets_dir / name)
    figures.append(f'<figure><img src="assets/{name}" alt="{html.escape(label)}"><figcaption>{html.escape(label)}</figcaption></figure>')
(dest / "comparison.md").write_text(report.replace("../assets/", "assets/"))
(dest / "index.html").write_text(
    "<!doctype html><html lang=zh-CN><meta charset=UTF-8><title>MOSS image edit benchmark</title>"
    "<style>body{font:16px system-ui;max-width:100ch;margin:3rem auto;padding:1rem}pre{white-space:pre-wrap}"
    ".pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:1rem}"
    "figure{margin:0}img{width:100%;display:block}figcaption{padding:.5rem 0}</style>"
    "<h1>MOSS 图生图对比</h1><div class=pair>" + "".join(figures) + "</div><pre>" +
    html.escape(report) + "</pre><h2>CI 遮罩验收</h2><pre>" +
    html.escape(json.dumps(stats, indent=2)) + "</pre></html>"
)
