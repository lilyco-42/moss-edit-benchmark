"""ComfyUI API graphs matching the tested MOSS presets."""
from dataclasses import dataclass
import json
import os
import re


@dataclass(frozen=True)
class Models:
    unet: str = "moss_image_sft_int8_convrot.safetensors"
    text: str = "qwen3.5_9b_w4a8_gptq.safetensors"
    vae: str = "flux2-vae_small.safetensors"
    edit: str = "moss_image_edit_lora_rank_64_bf16.safetensors"
    dmd: str = "bench-dmd.safetensors"

    @classmethod
    def from_environment(cls):
        d = cls()
        return cls(*(os.getenv(k, getattr(d, field)) for field, k in (
            ("unet", "MOSS_UNET_MODEL"), ("text", "MOSS_TEXT_ENCODER"),
            ("vae", "MOSS_VAE_MODEL"), ("edit", "MOSS_EDIT_MODEL"),
            ("dmd", "MOSS_DMD_MODEL"))))


def ref(n, slot=0):
    return [str(n), slot]


def node(kind, **inputs):
    return {"class_type": kind, "inputs": inputs}


def canvas(value):
    m = re.fullmatch(r"(\d{3,4})x(\d{3,4})", value)
    if not m:
        raise ValueError("尺寸格式必须为 宽x高。")
    w, h = map(int, m.groups())
    if not (256 <= w <= 1280 and 256 <= h <= 1280
            and w % 16 == h % 16 == 0 and w * h <= 1024**2):
        raise ValueError("宽高须为 16 的倍数，范围 256–1280，总像素不超过 1048576。")
    return w, h


def common(m, prefix):
    return {
        "30": node("UNETLoader", unet_name=m.unet, weight_dtype="default"),
        "33": node("CLIPLoader", clip_name=m.text, type="moss_image", device="default"),
        "34": node("VAELoader", vae_name=m.vae),
        "38": node("VAEDecode", samples=ref(37), vae=ref(34)),
        "9": node("SaveImage", images=ref(38), filename_prefix=prefix),
    }


def text_graph(models, preset, prompt, negative, size, seed, prefix):
    if preset not in ("sft30", "dmd8"):
        raise ValueError("不支持的文生图预设。")
    w, h = canvas(f"{size[0]}x{size[1]}")
    g = common(models, prefix)
    positive = json.dumps({"summary": {"caption": prompt}, "items": []},
                          ensure_ascii=False, separators=(",", ":"))
    g.update({
        "28": node("EmptyFlux2LatentImage", width=w, height=h, batch_size=1),
        "39": node("CLIPTextEncode", clip=ref(33), text=positive),
        "36": node("CLIPTextEncode", clip=ref(33), text=negative),
    })
    model, steps, cfg = ref(30), 30, 3.0
    if preset == "dmd8":
        g["31"] = node("LoraLoaderModelOnly", model=model, lora_name=models.dmd, strength_model=.7)
        model, steps, cfg = ref(31), 8, 1.0
    g["37"] = node("KSampler", model=model, positive=ref(39), negative=ref(36),
                   latent_image=ref(28), seed=seed, steps=steps, cfg=cfg,
                   sampler_name="euler", scheduler="simple", denoise=1.0)
    return g


def edit_graph(models, prompt, negative, source, mask, reference, seed, denoise, prefix, nested=False):
    g = common(models, prefix)
    g["8"] = node("LoadImage", image=source)
    g["31"] = node("LoraLoaderModelOnly", model=ref(30), lora_name=models.edit, strength_model=1.0)
    g["32"] = node("SkipLayerGuidanceDiTSimple", model=ref(31), double_layers="",
                   single_layers="22", start_percent=0.0, end_percent=1.0)
    g["800"] = node("LoadImageMask", image=mask, channel="red")
    g["801"] = node("VAEEncode", pixels=ref(8), vae=ref(34))
    g["802"] = node("SetLatentNoiseMask", samples=ref(801), mask=ref(800))
    images = {"image_0": ref(8)}
    if reference:
        g["810"] = node("LoadImage", image=reference)
        images["image_1"] = ref(810)
    extra = {"images": images} if nested else {"images." + k: v for k, v in images.items()}
    for i, caption in ((39, prompt), (36, negative)):
        g[str(i)] = node("TextEncodeMOSSImageEdit", prompt=caption, clip=ref(33),
                         vae=ref(34), edit_format="Moss-Image-Edit", image_strength=1.0, **extra)
    g["37"] = node("KSampler", model=ref(32), positive=ref(39), negative=ref(36),
                   latent_image=ref(802), seed=seed, steps=30, cfg=4.0,
                   sampler_name="euler", scheduler="normal", denoise=denoise)
    return g
