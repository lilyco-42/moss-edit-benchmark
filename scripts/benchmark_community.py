"""Run the public SFT community adapters on an already prepared ComfyUI Colab."""
import copy
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path("/content/moss-mei-edit")
ROOT = OUT / "ComfyUI"
RUN = OUT / "community-benchmark"
ANIME = "https://huggingface.co/axiomofmind/Moss-image-anime-lora/resolve/main/MOSS-Image-Anime-LoRA-ComfyUI.safetensors"
ANIME_SHA = "6661f88183757c7be9044578d3907335d6abe83a736995bd502b78db2c5b83cf"
DMD = "https://huggingface.co/lodestones/MOSS-Image-SFT-8-steps-dmd/resolve/f95df83/lora_latest.safetensors"
PROMPT = ("A simple 2D anime watercolor illustration: two dark-haired girls pause on a green riverside path "
          "with vanilla ice cream, low bridge on the horizon, soft thin colored pencil contours, pale colors, "
          "simplified flat skin, subdued shadows, no photographic or glossy rendering.")
NEGATIVE = "text, watermark, photographs, hyperrealistic skin, extra fingers, plastic highlights"


def get(url, name, digest=None):
    path = ROOT / "models" / "loras" / name
    if not path.is_file():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "-fLsS", "--retry", "2", "--max-time", "360", "-o", tmp, url], check=True)
        tmp.replace(path)
    if digest:
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Anime LoRA SHA-256 mismatch")
    return path.name


def request(path, data=None):
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request("http://127.0.0.1:8188"+path, data=body, headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=25) as res:
        return json.load(res)


def node(kind, **inputs):
    return {"class_type": kind, "inputs": inputs}


def model_with(g, filename, strength, source):
    g["880"] = node("LoraLoaderModelOnly", model=source, lora_name=filename, strength_model=strength)
    return ["880", 0]


def txt_graph(edit, lora=None, strength=0, steps=30, cfg=3.0, scene_graph=False):
    g = {k: copy.deepcopy(edit[k]) for k in ("30","33","34","38","9")}
    positive = PROMPT
    if scene_graph:
        positive = json.dumps({"summary":{"caption":PROMPT},"items":[]}, separators=(",",":"))
    g["28"] = node("EmptyFlux2LatentImage", width=768, height=512, batch_size=1)
    g["39"] = node("CLIPTextEncode", clip=["33",0], text=positive)
    g["36"] = node("CLIPTextEncode", clip=["33",0], text=NEGATIVE)
    model = model_with(g,lora,strength,["30",0]) if lora else ["30",0]
    g["37"] = node("KSampler", model=model, positive=["39",0], negative=["36",0], latent_image=["28",0],
                   seed=42301, steps=steps, cfg=cfg, sampler_name="euler", scheduler="simple", denoise=1.0)
    return g


def run(label, g, retain):
    g["9"]["inputs"]["filename_prefix"] = "COMMUNITY-" + label
    t = time.monotonic()
    try:
        pid = request("/prompt", {"prompt":g})["prompt_id"]
    except urllib.error.HTTPError as e:
        raise ValueError(e.read().decode()[:3800]) from e
    print("COMMUNITY_RUNNING",label,pid,flush=True)
    for _ in range(155):
        item = request("/history/"+pid).get(pid,{})
        if item:
            if item["status"].get("status_str")!="success":
                raise RuntimeError(str(item["status"])[:4000])
            dst = RUN/(label+".png")
            im = item["outputs"]["9"]["images"][0]
            src = ROOT/"output"/im["subfolder"]/im["filename"]
            with Image.open(src) as im:
                ratio = im.size
                if retain:
                    base=Image.open(ROOT/"input"/"aoi-riverside.jpg").convert("RGB")
                    mask=Image.open(ROOT/"input"/"mask.png").convert("L").resize(base.size)
                    cand=im.convert("RGB").resize(base.size,Image.Resampling.LANCZOS)
                    img=Image.composite(cand,base,mask)
                    assert all(a==b or m for a,b,m in zip(base.getdata(),img.getdata(),mask.getdata()))
                    img.save(dst)
                else:
                    im.save(dst)
            with dst.open("rb") as f:
                digest=hashlib.file_digest(f,"sha256").hexdigest()
            messages=item.get("status",{}).get("messages",[])
            times={k:v.get("timestamp") for k,v in messages if k in ("execution_start","execution_success")}
            elapsed = (times["execution_success"]-times["execution_start"])/1000 if all(times.get(x) for x in ("execution_success","execution_start")) else None
            return {"case":label,"status":"generated","wall_s":round(time.monotonic()-t,2),
                    "server_s":elapsed,"native_size":ratio,"sha256":digest,"file":dst.name,
                    "outside_mask_changed":0 if retain else None}
        time.sleep(2)
    raise TimeoutError(label)


def main():
    assert (OUT/"moss-edit-workflow-api.json").is_file(), "Run masked baseline cell first"
    RUN.mkdir(parents=True,exist_ok=True)
    edit=json.loads((OUT/"moss-edit-workflow-api.json").read_text())
    data=[]
    def record(row):
        data.append(row)
        (RUN/"results.json").write_text(json.dumps(data,ensure_ascii=False,indent=2))
        print("COMMUNITY_RESULT",json.dumps(row,ensure_ascii=False),flush=True)
    names={}
    for name,url,file,digest in (("anime",ANIME,"bench-anime.safetensors",ANIME_SHA),
                                 ("dmd",DMD,"bench-dmd.safetensors",None)):
        try:
            names[name]=get(url,file,digest)
        except Exception as e:
            record({"case":name,"status":"weight_download_failed","error":str(e)[:420]})
    record({"case":"mfxq2l-SFT-2D","status":"blocked_gated","detail":"Hugging Face account approval required; not downloaded"})
    with (RUN/"comfy.log").open("w") as log:
        p=subprocess.Popen([sys.executable,"main.py","--listen","127.0.0.1","--port","8188","--lowvram",
                            "--fp16-unet","--fp16-text-enc","--disable-all-custom-nodes"],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(70):
                if p.poll() is not None: raise RuntimeError("ComfyUI exited; check comfy.log")
                try: request("/system_stats"); break
                except OSError: time.sleep(2)
            else: raise TimeoutError("ComfyUI start")
            tests=[("edit-chinoll",copy.deepcopy(edit),True),("text-base",txt_graph(edit),False)]
            if "anime" in names:
                style=copy.deepcopy(edit)
                style["32"]["inputs"]["model"]=model_with(style,names["anime"],.45,["31",0])
                tests += [("edit-chinoll-anime",style,True),("text-anime",txt_graph(edit,names["anime"],.65),False)]
            if "dmd" in names:
                tests += [("speed-control-30",txt_graph(edit,steps=30,cfg=3,scene_graph=True),False),
                          ("speed-dmd-8",txt_graph(edit,names["dmd"],.7,steps=8,cfg=1,scene_graph=True),False)]
            for label,graph,retain in tests:
                try: record(run(label,graph,retain))
                except Exception as e: record({"case":label,"status":"failed","error":str(e)[:2500]})
        finally:
            p.terminate()
            try: p.wait(10)
            except subprocess.TimeoutExpired: p.kill()
    images=[v for v in data if v.get("status")=="generated"]
    if images:
        board=Image.new("RGB",(720,265*((len(images)+1)//2)),"white")
        draw=ImageDraw.Draw(board)
        for i,v in enumerate(images):
            x,y=(i%2)*360,(i//2)*265
            draw.text((x+8,y+4),v["case"],fill="black")
            with Image.open(RUN/v["file"]) as im:
                im.thumbnail((350,235))
                board.paste(im,(x+4,y+24))
        board.save(RUN/"contact-sheet.png")
    print("COMMUNITY_DONE",flush=True)


if __name__=="__main__":
    main()
