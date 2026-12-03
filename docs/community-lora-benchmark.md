# MOSS-Image 社区 LoRA 参考报告

五款候选已实测四款，剩一款需 Hugging Face 访问授权。v2 仅为额外对照，不计入四款。点赞是 2026-12-03 的热度快照，不是画质分。

| 方案 | 赞 | 当前证据 | 实验或限制 |
| --- | ---: | --- | --- |
| [Chinoll Edit](https://huggingface.co/chinoll/Moss-Image-Edit) | 160 | 已在 L4 实跑；见[换装对比](comparison.md) | 换装继续使用现有编辑流程；本次同输入加动漫 LoRA 未改善角色识别。 |
| [Axiomofmind Anime](https://huggingface.co/axiomofmind/Moss-image-anime-lora) | 20 | 已完成 L4 文生图与编辑对照 | 文生图 0.65、编辑叠加 0.45；后者仍未替换粉发角色。 |
| [mfxq2l SFT 2D](https://huggingface.co/mfxq2l/MOSS-Image-SFT-lora-Anime) | 1 | 未下载、未跑 | Hugging Face 权重文件需要账户接受访问条件。 |
| [Lodestones 8-step DMD](https://huggingface.co/lodestones/MOSS-Image-SFT-8-steps-dmd) | 276 | 公开演示已出图；L4 同卡 3 对已完成 | 同提示词、种子、尺寸与采样器，比较常规 30 步 CFG 3 和 DMD 8 步 CFG 1；不是参考图一致性测试。 |
| [Sorryhyun I2I：黑白线稿上色](https://huggingface.co/sorryhyun/MOSS-I2I-LORAs) | 44 | v5 已在 L4 出图；指定配色未通过 | 使用 Base 和原作者的 MOSS-Toolkit 参考注入，不能用 SFT 普通 LoRA 加载假装等效。 |

## 初次运行记录（已被下方结果更新）

现有 Colab 会话两次请求 L4。第一次回到 Connect，第二次复查仍显示 Allocating runtime；无新批次启动日志或图片。旧的 Chinoll 实测和本轮没有跑通的项目不能混作同一份实测。CachyOS 仅检测到 AMD 集成图形、约 9.5 GiB 可用内存，不能作为当前 CUDA/L4 工作流的等条件替代。未购买资源，未绕过 HF 权限。

后续 L4 成功分配，重新跑完编辑基线（遮罩外 0 像素改动）。社区脚本初次下载返回 404；校验后的脚本已重新载入，在任何适配器输出记录出现以前运行时断开。该次中断没有产出对照数据；下方记录后续实测，不报告未经同卡验证的速度倍率。T4 明确无 GPU 后端，A100 未接通。

## Hugging Face Spaces 独立实测

这批用公开托管的演示做功能验证，不占本轮 Colab，不上传用户图。端到端包含排队、处理和传回，不是纯 GPU 推理时间。

| 测试 | 配置 | 结果 |
| --- | --- | --- |
| [Lodestones 8-step DMD](https://huggingface.co/spaces/hugging-apps/moss-image-8-step-dmd) | 768×512、种子 42301、8 步、LoRA 0.7 | **出图，42.19 秒端到端**。河堤、桥、两支甜筒、不同颜色外套都可见；是文生图，没有锁原图上的人物。不能和 L4 上的重绘耗时计算加速倍率。 |
| [Sorryhyun 上色示例 v2](https://huggingface.co/spaces/hugging-apps/moss-image-colorize) | 30 步、CFG 3、LoRA 1.0、种子 42107，合成黑白线稿 | **出图，15.65 秒端到端；未有效上色**。实际输出 512×512，未见要求的红围巾和蓝衣，RGB 最大最小通道差大于 20 的像素为 0。演示源码所载为 ref_v2，**不代表 v5 的效果**。 |

![八步版真实输出](../assets/community-smoke/dmd-8-output.webp)

| 自制测试线稿 | v2 返回图 |
| --- | --- |
| ![线稿](../assets/community-smoke/lineart-fixture.png) | ![v2 返回图](../assets/community-smoke/colorize-v2-output.webp) |

原始返回文件为 WebP，未转码；参数、耗时与 SHA-256 见 [DMD 日志](../assets/community-smoke/dmd-metrics.json) 和 [上色日志](../assets/community-smoke/color-metrics.json)。本节上色图仅是 v2；独立的 v5 实测见下文。

## Axiomofmind Anime：L4 同环境试跑

底模 SFT INT8，动漫 LoRA 为作者的原生 ComfyUI 文件，SHA-256 已核对。下表是四次实际生成的单样本服务器耗时，不含首次下载、运行环境准备，且次序不同，不能当稳定性能结论。

| 用途 | 对照 | 加动漫 LoRA | 实际观察 |
| --- | ---: | ---: | --- |
| 文生图 768×512 | 14.373 秒 | 14.441 秒，强度 0.65 | 可生成自然的二维河岸场景；仅一组样本，不能把微小时间差当速度变化。 |
| 同一原图局部换装 | 28.478 秒 | 37.659 秒，强度 0.45 | 两张回拼后遮罩外均为 0。叠加版仍然是粉发葵，未实现见崎鸣换人。此 LoRA 不进当前默认换装流程。 |

四图在 Colab 的动漫测试单元有实际预览；仓库未收录这四个 PNG。结果校验：

- edit-chinoll-anime: `ba12fc97d94f7392c6f5f31768d6493ec7b7d2f66081982ef9088667a60587a6`
- text-anime: `9642f237b33a9a174924a4a25ba7bcd60bdbe90e012c16a05d2411ea3d6490b6`
- edit-chinoll: `ae4362869b3c60f06714a3828b25edbae7676455f918466fe7b057f8cf981050`
- text-base: `cfbdaf33c915b6125690fb4946cc41150cc0f11e8572196ce3b8b6a0db254a36`

## 复现与验收

- Colab L4、ComfyUI 原生 SFT INT8；先跑[遮罩基线](../notebooks/MOSS-Image-Mei-Masked-Colab.ipynb)，再跑[社区测试脚本](../scripts/benchmark_community.py)。
- 文生图固定 768×512、种子 42301。Anime 单测和 Edit 叠加分开；记录校验值和运行时间。编辑的遮罩外变更为零只衡量像素保护。
- 单独在 Base 环境跑[作者线稿上色工作流](https://huggingface.co/sorryhyun/MOSS-I2I-LORAs/blob/main/colorize/moss-i2i-colorize-v5.json)，用自制黑白线稿评价保线、着色和溢色。不使用作者样图冒充本次结果。
- 用户给的图只保留在私聊，不作为本报告附件。

### 复现实验：sorryhyun Colorize v5

`scripts/benchmark_colorize_v5.py` 使用作者的 Base + v5 参考线稿隔离流程（作者 CLI 配置，30 步），而非公用演示的 v2。仅需合成黑白线稿。该脚本已在 Colab NVIDIA L4 运行并输出 v5 PNG；v2 的结果不代表 v5。现有 GPU 运行环境中执行 `python scripts/benchmark_colorize_v5.py --root /content/moss-colorize-v5`。


#### v5 实测验收（Colab L4）

- 使用锁定版本的 MOSS-Image-Base 与 sorryhyun Colorize v5，作者 CLI 的参考隔离流程，768×768、30 步、seed 42107；用合成黑白线稿，不用用户参考图。
- **生成通过，指定色未通过。** 构图、线条与各区域边界总体保留，确实着色；但要求的黑发/红围巾/深蓝外套，实际分别为浅灰、粉红、浅蓝。适合作为淡彩底稿，不建议直接用于要求精确配色的流程。
- 目视验收来源：原始 Colab 第 7 格的 PNG 输出（私有笔记本）。仓库未包含该 PNG 文件，不填未核实的推理秒数；不是 v2 结果，也不是八步版。
- 五项状态：Chinoll Edit、Axiomofmind Anime、Lodestones 八步、Sorryhyun Colorize v5 皆已实测；mfxq2l 2D LoRA 仍因模型权重尚未获准访问而未运行。

### 最后一款：获授权后的补测

已准备只跑这一项的 [A/B 脚本](../scripts/benchmark_mfxq2l.py)。在现有 SFT 工作流里，使用通过官方授权取得的本地 `.safetensors`，并与官方文件 SHA-256 核对。脚本不请求账号凭据，也不访问受限权重：`python scripts/benchmark_mfxq2l.py --adapter /path/model.safetensors --sha256 <official-sha256>`。两张用同提示词、同种子，唯一变量是是否加 0.65 强度的适配器。当前仅做了脚本和校验测试，并未运行该 2D 权重。

### 八步版：同卡速度对照

已加入[配对测速脚本](../scripts/benchmark_speed_pair.py)。同一张 L4 先分别预热，之后交替跑三对；每对使用相同提示词、种子、尺寸和采样器。对比 30 步 SFT（CFG 3）和 8 步 DMD（CFG 1，适配器强度 0.7）两种实际用法，报告 ComfyUI 服务耗时和本地端到端耗时的中位数。不把公开演示的 42.19 秒计入，也不把这项当成单独测量步数影响。脚本已通过本机测试，并在 L4 上实际生成下列 6 张图（另有 2 张预热，不计入）。


| 种子 | SFT 30 服务耗时 | DMD 8 服务耗时 | SFT 30 本地端到端 | DMD 8 本地端到端 |
| ---: | ---: | ---: | ---: | ---: |
| 42301 | 12.002 s | 3.375 s | 12.55 s | 4.21 s |
| 42302 | 12.097 s | 1.854 s | 14.21 s | 2.21 s |
| 42303 | 11.922 s | 3.240 s | 12.50 s | 4.22 s |
| **各臂中位数** | **12.002 s** | **3.240 s** | **12.55 s** | **4.21 s** |

NVIDIA L4，ComfyUI `9e7bef5`；预热后，**每对耗时倍率的中位数**为服务端 **3.68×**、本地端到端 **2.98×**。这是从 ComfyUI 开始执行到成功与客户端提交到获取产物的耗时，不是纯 GPU 核函数时间。不含首次下载、排队或远程网络。DMD 适配器校验通过，未见适配器加载警告。

#### 六图验收：两种方案的优缺点

| 方案 | 优点 | 缺点 |
| --- | --- | --- |
| **SFT 30 步** | 水彩纸纹、低饱和配色和柔边更显眼，更贴近本次提示词里的淡彩手绘风格。两个人物、甜筒和河堤在三张图里都能辨认。 | 服务耗时中位数 12.002 秒；当作小图浏览时，浅色服装容易和背景融在一起，表情和轮廓没有八步版醒目。 |
| **DMD 8 步** | 服务耗时中位数 3.240 秒，三组均快于 30 步。线条、表情、校服与背景分离得更明显，河面和天空的蓝色也更清楚。三张都保留了两个人物、甜筒、河岸这些提示词要素。 | 更接近轮廓清晰的动画插画，纸纹和粉彩感较弱。与同种子 30 步版相比，服装、发型、姿势或朝向会变；不适合作为保持人物或构图不变的替代方案。 |

| 种子 | 并排验收观察 |
| ---: | --- |
| 42301 | 两边都是河边站姿远景。八步版把左边人物转成侧身，浅连衣裙变成蓝裙和背包，显出更强的冷暖对比。 |
| 42302 | 两边都画出面对面吃冰淇淋。八步版把蹲姿改成坐姿，改用深蓝校服，树荫和人物轮廓更清晰。 |
| 42303 | 两边都靠近人物。八步版明显改变眼睛形状和视线，右边人物由较正的视角转成侧脸，面部辨识度高但和左图不是同一外观。 |

**实际用法：** 快速找构图、批量出草稿，先用八步；画风更想贴近淡水彩，就从 30 步开始。要锁原图人物、动作或背景，继续用专门的 Edit LoRA 与遮罩；这组是文生图，不是参考图编辑测试。样本仅为同一个提示词的三组配对，不能据此断定哪一种画质普遍更好。
