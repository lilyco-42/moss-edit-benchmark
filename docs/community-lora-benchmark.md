# MOSS-Image 社区 LoRA 参考报告

按用途对比，点赞为 2026-12-03 Hugging Face 页面快照，不是画质分。

| 方案 | 赞 | 当前证据 | 实验或限制 |
| --- | ---: | --- | --- |
| [Chinoll Edit](https://huggingface.co/chinoll/Moss-Image-Edit) | 160 | 已在 L4 实跑；见[换装对比](comparison.md) | 已在用的 ComfyUI 编辑 LoRA；同输入加动漫 LoRA 的对照待验收。 |
| [Axiomofmind Anime](https://huggingface.co/axiomofmind/Moss-image-anime-lora) | 20 | 本批待验收 | 同 SFT 单跑，再与 Edit 叠加测试 0.45，重点评价原图笔触。 |
| [mfxq2l SFT 2D](https://huggingface.co/mfxq2l/MOSS-Image-SFT-lora-Anime) | 1 | 未下载、未跑 | Hugging Face 权重文件需要账户接受访问条件。 |
| [Lodestones 8-step DMD](https://huggingface.co/lodestones/MOSS-Image-SFT-8-steps-dmd) | 276 | 本批待验收 | 同提示词、种子、尺寸与采样器，比较常规 30 步 CFG 3 和 DMD 8 步 CFG 1；不是参考图一致性测试。 |
| [Sorryhyun I2I：黑白线稿上色](https://huggingface.co/sorryhyun/MOSS-I2I-LORAs) | 44 | 权重与工作流已核对；尚未推理 | 使用 Base 和原作者的 MOSS-Toolkit 参考注入，不能用 SFT 普通 LoRA 加载假装等效。 |

## 本轮运行状态

现有 Colab 会话两次请求 L4。第一次回到 Connect，第二次复查仍显示 Allocating runtime；无新批次启动日志或图片。旧的 Chinoll 实测和本轮没有跑通的项目不能混作同一份实测。CachyOS 仅检测到 AMD 集成图形、约 9.5 GiB 可用内存，不能作为当前 CUDA/L4 工作流的等条件替代。未购买资源，未绕过 HF 权限。

后续 L4 成功分配，重新跑完编辑基线（遮罩外 0 像素改动）。社区脚本初次下载返回 404；校验后的脚本已重新载入，在任何适配器输出记录出现以前运行时断开。因此本轮仍没有动漫或八步对照数据，不报告速度倍率。T4 明确无 GPU 后端，A100 未接通。

## 复现与验收

- Colab L4、ComfyUI 原生 SFT INT8；先跑[遮罩基线](../notebooks/MOSS-Image-Mei-Masked-Colab.ipynb)，再跑[社区测试脚本](../scripts/benchmark_community.py)。
- 文生图固定 768×512、种子 42301。Anime 单测和 Edit 叠加分开；记录校验值和运行时间。编辑的遮罩外变更为零只衡量像素保护。
- 单独在 Base 环境跑[作者线稿上色工作流](https://huggingface.co/sorryhyun/MOSS-I2I-LORAs/blob/main/colorize/moss-i2i-colorize-v5.json)，用自制黑白线稿评价保线、着色和溢色。不使用作者样图冒充本次结果。
- 用户给的图只保留在私聊，不作为本报告附件。
