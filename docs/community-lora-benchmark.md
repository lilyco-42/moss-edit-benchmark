# MOSS-Image 社区 LoRA 参考报告

以可复现的用途为单位，不做跨任务总排名。点赞是 2026-12-03 查到的 Hugging Face 页面快照，不是模型效果分。

| 方案 | 点赞 | 当前证据 | 实验或限制 |
| --- | ---: | --- | --- |
| [Chinoll Edit](https://huggingface.co/chinoll/Moss-Image-Edit) | 160 | 已在 L4 实跑；历史记录见[换装对比](comparison.md) | 这就是现有 ComfyUI 编辑 LoRA；与动漫 LoRA 叠加的同输入对照另跑。 |
| [Axiomofmind Anime](https://huggingface.co/axiomofmind/Moss-image-anime-lora) | 20 | 权重作者公开提供；当前实测尚未验收 | 同 SFT 底模测独立生图，再与 Edit 叠加测试 0.45；按原图的简洁笔触评分。 |
| [mfxq2l SFT 2D Anime](https://huggingface.co/mfxq2l/MOSS-Image-SFT-lora-Anime) | 1 | 作者列出 SFT 兼容；未下载、未跑 | Hugging Face 文件需要登录并同意作者的访问条件。 |
| [Lodestones 8-step DMD](https://huggingface.co/lodestones/MOSS-Image-SFT-8-steps-dmd) | 276 | 当前实测尚未验收 | 固定提示词、种子、分辨率和采样器，比 30 步 CFG 3 与作者建议的 8 步 CFG 1。不是参考图保真测试。 |
| [Sorryhyun I2I：黑白线稿上色](https://huggingface.co/sorryhyun/MOSS-I2I-LORAs) | 44 | 作者权重与工作流已定位；未完成推理 | 使用 Base 而非 SFT。作者模板自带 MOSS-Toolkit 的参考注入节点，不能直接替换为普通 LoRA 加载。使用自制线稿试验，以线条保留和局部色彩正确为准。 |

## 复现

- 现用 ComfyUI 原生 SFT INT8、Qwen3.5 9B 与 FLUX.2 small VAE。先运行[遮罩基线 Notebook](../notebooks/MOSS-Image-Mei-Masked-Colab.ipynb)的新运行时，再运行 [社区测试脚本](../scripts/benchmark_community.py)。
- 文生图固定 768×512 与种子 42301。Anime 单测和 Edit 叠加分开；记录成功图片的 SHA-256、输出尺寸和采样时长。不同 CFG 的 DMD 对照是实践速度比较，不归因给单个变量。
- 编辑按固定遮罩回拼，遮罩外改动为 0 是验收项，不是图像质量得分；目视看角色、道具、笔触和接缝。
- [线稿上色原作者工作流](https://huggingface.co/sorryhyun/MOSS-I2I-LORAs/blob/main/colorize/moss-i2i-colorize-v5.json) 需要单独的 Base 与自定义节点。在它实跑前不能把作者样张当本次结果。
