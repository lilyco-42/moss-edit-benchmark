# MOSS 图生图：只替换右侧人物

对比同一张 Pinterest 河堤图的 GPT Image 重绘和 OpenMOSS MOSS-Image-SFT + Edit LoRA 重绘，并拆分 **基线观察、GPU 实测、无 GPU 的保留区域验收**。

- [换装对比：GPT Image 与 MOSS-Image](docs/comparison.md)
- [V7 调优参数：发丝、眼神和手部线条](docs/v7-style.md)
- [社区 LoRA 实测：生成、编辑、提速与上色](docs/community-lora-benchmark.md)
- [遮罩工作流与运行方法](docs/workflow.md)
- [一键部署 GPU 环境和中文网页](docs/deployment.md)：在 NVIDIA GPU 主机克隆仓库后运行 `./deploy.sh`。
- [GitHub Actions](../../actions)：生成 HTML 报告和验收 JSON，作为 Actions 构建产物上传。

参考：<https://jp.pinterest.com/pin/821132944594230262/>。仓库不转载 Pinterest 原始参考图、不含任何登录凭据、不公开用户的 Colab Notebook。不把合成测试当作模型质量实测。

`uv run --with-requirements requirements.txt python -m unittest discover -s tests -v`

- [Colab 局部重绘 Notebook](notebooks/MOSS-Image-Mei-Masked-Colab.ipynb)（遮罩基线已在 Colab L4 实测；后续版本见换装对比）。

目前五款社区候选已实测四款，最后一款权重受限，尚未测试。上色 v5 可以上色，但没有正确还原指定配色；在另做的 L4 同卡文生图对照中，八步版服务端的配对加速中位数为 3.68×（三对，不含下载）；不等同于换装速度。

| GPT Image | MOSS-Image（Colab 截图） |
|---|---|
| ![GPT Image 基线](assets/gpt-image-baseline.jpg) | ![MOSS 基线截图](assets/moss-colab-screenshot.jpg) |
