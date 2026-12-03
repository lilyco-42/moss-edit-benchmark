"use strict";
const by = (id) => document.getElementById(id);
const form = by("studio");
const radios = Array.from(form.querySelectorAll('input[name="preset"]'));
const source = by("source");
const maskFile = by("mask-file");
const reference = by("reference");
const base = by("base-canvas");
const mask = by("mask-canvas");
const context = mask.getContext("2d", {willReadFrequently: true});
const undo = [];
let stroke = null;
let painted = false;
let available = null;
let busy = false;
let job = null;
let sequence = 0;

const hints = {
  sft30: "使用原版 SFT 生成一张细节完整的图片。",
  dmd8: "适合快速起草，需要安装 DMD 适配器；画面质感与 SFT 不完全相同。",
  edit: "只有有色遮罩区域会改动；第二张图只提供视觉参考。",
};
const placeholders = {
  main: "例如：傍晚的海边咖啡馆，柔和水彩，橘猫趴在木窗台上。",
  edit: "例如：把涂到的领口改成白衬衣，领结改成暗红色。脸、头发和手不要改。",
};

function preset() {
  return radios.find((r) => r.checked).value;
}

function applyMode() {
  const edit = preset() === "edit";
  by("edit-fields").hidden = !edit;
  for (const input of [source, maskFile, reference]) input.disabled = !edit;
  by("size-field").hidden = edit;
  by("size").disabled = edit;
  by("strength-field").hidden = !edit;
  by("denoise").disabled = !edit;
  by("prompt").placeholder = edit ? placeholders.edit : placeholders.main;
  by("mode-hint").textContent = hints[preset()];
  const ready = available?.[preset()] ?? true;
  by("submit").disabled = busy || !ready;
}

for (const radio of radios) radio.addEventListener("change", applyMode);
for (const id of ["brush", "denoise"]) by(id).addEventListener("input", () => {
  by(id + "-value").value = id === "denoise" ? Number(by(id).value).toFixed(2) : by(id).value;
});

async function api(path, options) {
  const response = await fetch(path, {cache: "no-store", ...options});
  const packet = await response.json();
  if (!response.ok) {
    const detail = typeof packet.detail === "string" ? packet.detail : "请求未通过验证。";
    throw new Error(detail);
  }
  return packet;
}

async function refresh() {
  const button = by("connection");
  button.disabled = true;
  const copy = by("connect-copy");
  copy.textContent = "检查 GPU";
  button.dataset.state = "loading";
  try {
    const info = await api("/api/capabilities");
    available = info.presets;
    const hasReady = Object.values(available).some(Boolean);
    button.dataset.state = hasReady ? "ready" : "down";
    copy.textContent = hasReady ? "GPU 工作流可用" : info.connected ? "模型未就绪" : "GPU 尚未连接";
    button.title = info.detail || "点击重新检查可用预设";
    for (const r of radios) {
      r.disabled = !available[r.value];
      r.closest("label").title = r.disabled ? "缺少模型或工作流节点" : "";
    }
    if (!busy && !available[preset()] && hasReady) radios.find((r) => !r.disabled).checked = true;
  } catch (e) {
    button.dataset.state = "down";
    copy.textContent = "连接检查失败";
    button.title = e.message;
  } finally {
    button.disabled = false;
    applyMode();
  }
}

function canvasButtons() {
  by("undo-mask").disabled = undo.length === 0;
  by("reset-mask").disabled = !painted;
}
function clearMask() {
  context.clearRect(0, 0, mask.width, mask.height);
  undo.length = 0;
  painted = false;
  canvasButtons();
}
by("reset-mask").addEventListener("click", clearMask);
by("undo-mask").addEventListener("click", () => {
  const prior = undo.pop();
  if (!prior) return;
  context.putImageData(prior.pixels, 0, 0);
  painted = prior.painted;
  canvasButtons();
});

source.addEventListener("change", async () => {
  const seq = ++sequence;
  clearMask();
  by("editor").hidden = true;
  const file = source.files[0];
  if (!file) return;
  try {
    const bitmap = await createImageBitmap(file, {imageOrientation: "from-image"});
    if (seq !== sequence) { bitmap.close(); return; }
    if (Math.max(bitmap.width, bitmap.height) > 1280 || Math.min(bitmap.width, bitmap.height) < 64 ||
        Math.ceil(bitmap.width / 16) * Math.ceil(bitmap.height / 16) * 256 > 1048576) {
      bitmap.close();
      source.value = "";
      throw new Error("此原图超出工作流范围，先缩放到 1280 像素以内，且总像素不超过约 100 万。");
    }
    base.width = mask.width = bitmap.width;
    base.height = mask.height = bitmap.height;
    base.getContext("2d").drawImage(bitmap, 0, 0);
    bitmap.close();
    maskFile.value = "";
    by("editor").hidden = false;
  } catch (e) {
    status(e.message, true);
  }
});

function point(event) {
  const b = mask.getBoundingClientRect();
  return {x: Math.max(0, Math.min(mask.width, (event.clientX-b.left) * mask.width / b.width)),
          y: Math.max(0, Math.min(mask.height, (event.clientY-b.top) * mask.height / b.height))};
}
function dot(x, y, r) {
  context.fillStyle = "#7fffd7";
  context.beginPath(); context.arc(x, y, r, 0, Math.PI * 2); context.fill();
}
mask.addEventListener("pointerdown", (e) => {
  if (!e.isPrimary || (e.pointerType === "mouse" && e.button !== 0)) return;
  undo.push({pixels: context.getImageData(0, 0, mask.width, mask.height), painted});
  if (undo.length > 6) undo.shift();
  stroke = {id: e.pointerId, ...point(e)};
  mask.setPointerCapture(e.pointerId);
  dot(stroke.x, stroke.y, Number(by("brush").value) / 2);
  maskFile.value = "";
  painted = true;
  canvasButtons();
});
mask.addEventListener("pointermove", (e) => {
  if (!stroke || stroke.id !== e.pointerId) return;
  const p = point(e);
  context.strokeStyle = "#7fffd7";
  context.lineWidth = Number(by("brush").value);
  context.lineCap = "round";
  context.beginPath(); context.moveTo(stroke.x, stroke.y); context.lineTo(p.x, p.y); context.stroke();
  stroke = {id: e.pointerId, ...p};
});
for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) mask.addEventListener(type, (e) => {
  if (stroke?.id === e.pointerId) stroke = null;
});

function status(text, error = false) {
  const live = by("status"); live.textContent = text;
  live.classList.toggle("error", error);
}
function preview(state, headline, caption) {
  by("preview").dataset.state = state;
  by("empty").hidden = state === "done";
  by("picture").hidden = state !== "done";
  by("download").hidden = state !== "done";
  by("empty-title").textContent = headline;
  by("empty-caption").textContent = caption;
}
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function follow(id) {
  let last = null;
  let failedRequests = 0;
  while (id === job) {
    let result;
    try {
      result = await api("/api/jobs/" + id);
      failedRequests = 0;
    } catch (e) {
      if (++failedRequests >= 5) throw e;
      status("正在重新连接任务…");
      await pause(2000);
      continue;
    }
    if (result.state === "done") {
      by("picture").src = result.image;
      by("download").href = result.image + "?download=true";
      by("metrics").textContent = "种子 " + result.seed +
        (result.changed_outside_mask === 0 ? " · 遮罩外改动 0 像素" : "");
      preview("done", "", "");
      status("成图完成 · " + result.seconds + " 秒");
      return;
    }
    if (result.state === "error") throw new Error(result.error || "GPU 未返回可用结果。");
    if (result.stage !== last) {
      last = result.stage;
      status(result.stage);
      preview("running", result.stage, "保持页面打开，成图会自动显示。");
    }
    await pause(1200);
  }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (busy) return;
  busy = true;
  applyMode();
  try {
    if (!by("prompt").value.trim()) throw new Error("请输入提示词。");
    const params = new FormData(form);
    if (preset() === "edit") {
      if (!source.files.length) throw new Error("请先上传原图。");
      if (!reference.files.length) params.delete("reference");
      if (!maskFile.files.length) {
        params.delete("mask");
        if (!painted) throw new Error("请在原图上涂抹遮罩，或上传遮罩。");
        const file = await new Promise((resolve) => mask.toBlob(resolve, "image/png"));
        if (!file) throw new Error("遮罩未导出，请重试。");
        params.set("mask", file, "drawn-mask.png");
      }
    }
    by("metrics").textContent = "";
    preview("running", "正在提交", "连接 GPU 工作流");
    status("提交中");
    const reply = await api("/api/jobs", {method: "POST", body: params});
    job = reply.id;
    await follow(job);
  } catch (e) {
    preview("error", "未生成图片", "下方显示具体原因。");
    status(e.message, true);
  } finally {
    busy = false;
    applyMode();
  }
});

by("connection").addEventListener("click", refresh);
applyMode();
refresh();
