# 局部重绘与验收

准备 ComfyUI 原版 MOSS-Image Edit API JSON、原图、以及手工遮罩。遮罩白色表示可重绘，黑色表示锁定。在右侧角色边缘留少量过渡区，避开路、河岸和左侧人物。开启 MOSS-Image-SFT、官方模板使用的 Edit LoRA、文本编码器及 VAE。不安装额外自定义节点。

1. 将原图与遮罩按相同宽高缩放到 16 的倍数，作为 ComfyUI 的 `source.png` 与 `mask.png`；另存未缩放原图与未缩放原遮罩供最后回拼。使用同一几何变换，不裁切或自动居中。
2. `python scripts/patch_graph.py edit-api.json masked-api.json --denoise 0.72`。工具只接受对应 ComfyUI 原版模板导出的 API JSON，保留正负条件中的源图和 Edit LoRA。在工作流中把角色提示写清楚，避免重复描述左侧和场景。
3. 在已配置 GPU 的 ComfyUI 上执行该 API JSON，取回候选图。最后用原分辨率回拼：
   `python scripts/protect.py original.png candidate.png original-mask.png local/result.png --mask-resize-candidate`。脚本输出保护范围、变更像素、SHA-256。遮罩外任何变化即验收失败，遮罩内完全无变化同样失败。
4. 对比 seed 42043 的 0.62、0.72、0.82，保留身份和接缝最好的版本。全程不把尚未生成的 GPU 图写进实测结论。

结论分两层：CI 证明代码保护非编辑区域，不证明见崎鸣画得像。最终人眼验收必须对照原图检查左侧是否原样、右侧眼罩与头发是否准确、手势与冰淇淋是否自然。
