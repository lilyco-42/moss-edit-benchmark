# 基线对比：河堤冰淇淋 → 见崎鸣

## 同一输入与目标

Pinterest 参考图右侧是粉发的葵。替换为《Another》的见崎鸣，保持冰淇淋、左侧角色、原有桥与河堤、取景和色彩关系。两版对比是同一张参照图，但使用各自的参数，不是随机种子或算力等条件完全一致的横评。

| 指标 | GPT Image 基线 | MOSS-Image-SFT + Edit LoRA 基线 |
|---|---|---|
| 左侧角色 | 保留深色长发、黄色开衫与书包 | 深色头发变粉，角色外观串位 |
| 河堤、桥与构图 | 大体保留原场景，人物和河岸有轻微重画，非像素级锁定 | 桥梁、栏杆、河岸及取景明显变化 |
| 右侧身份 | 黑色短发、白眼罩、红色领结，特征更贴近要求 | 白眼罩和黑发存在，但发型偏厚圆，眼罩像方形敷料，辨识度下降 |
| 道具与手势 | 两支冰淇淋保留，右手动作有调整 | 道具保留，两个角色的手势都有重释 |
| 可复现的推理时间 | 未记录可比值 | Colab NVIDIA L4，ComfyUI 日志 40.29 秒；30 步采样约 24 秒，均不含下载 |
| 原图附件 | GPT Image 结果此前已发送 | Colab 的成图截图已收录；不是原始 PNG |

观察来自实际两张成图。没有填入未测的像素分数，也没有把失败区域计作通过。界面预览不算原 PNG 交付。

## 基线图

| GPT Image（原成图缩小预览） | MOSS-Image-SFT + Edit LoRA（用户提供的 Colab 成图截图，裁边） |
|---|---|
| ![GPT Image 河堤重绘](../assets/gpt-image-baseline.jpg) | ![MOSS-Image 河堤重绘截图](../assets/moss-colab-screenshot.jpg) |

并排可见：GPT Image 保留了左边原来的深色头发和远景的低平桥梁，MOSS 把左侧头发改成了粉色，又把远景换成醒目的拱桥；两版都画出了眼罩和冰淇淋，MOSS 的眼罩更方、刘海更齐。截图不等于原始渲染文件，因此只做可视对比，不拿它计算模型像素误差、细节分辨率或压缩差异。

## 为什么改法要变

MOSS 的图片参考和编辑 LoRA 给了约束，但原流程使用空 latent、denoise 1.0，对整帧重新采样。缩短提示词不能锁定左侧和背景。

**改法：** 原图 VAE 编码 → 只给右侧角色区域加噪声遮罩 → 保留编辑 LoRA 和原图条件 → 对齐后与原图按遮罩合成 → 自动拒绝遮罩外像素差异。改进版的像素保护已用合成测试验证；真实角色质量必须下一次 GPU A/B 后单独评判。

起始参数：seed 42043、30 steps、CFG 4、denoise 0.72；对比 denoise 0.62/0.82，固定其它参数。先以左眼白色眼罩、黑色下颌长度短发、右眼色调、右手冰淇淋为身份验收，再排除多指、头发接缝、边缘色差。必要时增加有明确使用权的见崎鸣参考图，保持左侧像素锁定。

## 来源

- [ComfyUI 的 MOSS-Image 编辑说明](https://docs.comfy.org/tutorials/image/moss-image/moss-image#image_moss_image_edit)
- [ComfyUI 编辑模板](https://github.com/Comfy-Org/workflow_templates/blob/main/templates/image_moss_image_edit.json)
- [OpenMOSS MOSS-Image](https://github.com/OpenMOSS/MOSS-Image)
