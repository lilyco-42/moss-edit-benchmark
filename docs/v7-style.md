# 见崎鸣局部重绘：保留 V7 的动画手部

同一场景的风格评审选择 **V7（种子 42107）**。此前推荐的 V9 在消除残影、收紧握姿上占优，但手指的明暗、关节和指甲描绘更接近写实，和左侧较简练的动画水彩不统一。这不是像素锁定失败，也不应通过增加写实细节来解决。

V8 的两个手部候选是 **42111、42132**；它们不是 V6。V8 和 V9 重画的是手和甜筒周边，没有重新生成眼神、发型或校服。选回 V7 不需要牺牲这些细节。保留原图的左侧人物与背景。

## V7 实跑配置

| 阶段 | 参数 / 做法 |
| --- | --- |
| 局部遮罩基线 | MOSS-Image-SFT INT8 + Edit LoRA；Euler / normal；30 步；CFG 4；Colab L4 |
| 双参考换人 | 原图作构图参考，GPT Image 的角色裁切作身份参考；denoise 0.91，种子 42043 |
| 去粉色残丝 | 仅预清理右侧残丝颜色并重绘；denoise 0.93，种子 42056 |
| 校服修正 | 在遮罩内预先压低黄外套饱和度，再局部换成深色校服；denoise 0.86，种子 42061 |
| 发缘及握姿细化 | 局部柔化；denoise 0.74，种子 42071 |
| V7 裁切重绘 | 原图坐标裁切 (342, 0, 685, 436)，放大到 640×816；denoise 0.90，种子 42107；回拼原尺寸 685×436 |
| 验收 | L4 实测 32.80 秒（不含准备）；遮罩外零像素改动；独立评价角色辨识度、持筒动作及笔触是否与左侧统一 |

依旧以原图的软水彩和彩铅线条为目标；GPT Image 仅提供角色参考，不直接贴入输出，这也不是两模型的独立盲测。

## 再修手部时的提示词与验收

只在确实需要时修指尖残影，不重做整只手。低对比、低饱和、薄线、简化形状，比真实肤色层次或指甲高光更重要。用 V7 手和原图左侧手作画风参考，不再用偏写实的手部近景作风格参考。以下是后续局部修补的建议，**并非声称新一轮已跑完**。

**正向：**
> Edit the right girl's fingertips only. Match the hand drawn on the left: simple 2D anime finger shapes, thin soft pencil contours, flat pale peach with one faint watercolor shadow. Keep the V7 gesture, scale and the same vanilla ice cream cone. Preserve the face, hair, school uniform and background.

**负向：**
> photorealistic hands, realistic skin texture, detailed nails, shiny nail highlights, strong knuckle shading, saturated red joints, extra fingers, ghost fingers

**验收顺序：** 与左侧的线条和色块一致 → 不多指、不残影 → 手和甜筒没换位置 → 遮罩外零像素变化。单张图的局部偏好不等于模型的通用性能。

已发布的 [Colab 基础 Notebook](../notebooks/MOSS-Image-Mei-Masked-Colab.ipynb) 可复现首轮遮罩方案；上表记录后续 GPU 实验，仓库目前没有 V7 原 PNG。
