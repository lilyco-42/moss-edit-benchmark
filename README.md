# MOSS 图生图：只替换右侧人物

对比同一张 Pinterest 河堤图的 GPT Image 重绘和 OpenMOSS MOSS-Image-SFT + Edit LoRA 重绘，并拆分 **基线观察、GPU 实测、无 GPU 的保留区域验收**。

- [初版对比和改进计划](docs/comparison.md)
- [改进流程与运行方法](docs/workflow.md)
- [GitHub Actions](../../actions)：生成 HTML 报告和验收 JSON，作为 Actions 构建产物上传。

参考：<https://jp.pinterest.com/pin/821132944594230262/>。仓库不转载 Pinterest 原始参考图、不含任何登录凭据、不公开用户的 Colab Notebook。不把合成测试当作模型质量实测。

`uv run --with-requirements requirements.txt python -m unittest discover -s tests -v`

- [Colab 局部重绘 Notebook](notebooks/MOSS-Image-Mei-Masked-Colab.ipynb)（代码语法已验，真实 GPU 对比待跑）。

| GPT Image | MOSS-Image（Colab 截图） |
|---|---|
| ![GPT Image 基线](assets/gpt-image-baseline.jpg) | ![MOSS 基线截图](assets/moss-colab-screenshot.jpg) |
