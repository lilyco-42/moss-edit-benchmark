# 在自己的显卡上运行 MOSS Studio

同一个仓库把模型环境、模型下载与网页一起打包。适合能运行 Docker 的 NVIDIA GPU 主机或 GPU 云虚拟机，不必用 Colab。不包含已受限的权重，也不需要把个人参考图交给第三方演示站。

## 一条命令启动

在 Linux x86-64 GPU 主机上安装 [NVIDIA 驱动 580 系列或更新版](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html)、Docker Engine、Buildx、Compose 2.30+ 与 NVIDIA Container Toolkit。优先选和实测一致的 NVIDIA L4；同机 30/8 步实测见 [LoRA 报告](community-lora-benchmark.md)，这不代表所有显卡都验证过。首次构建和下载需外网。默认权重约 14.5 GB，另需镜像层和输出空间；建议预留至少 45 GB 磁盘。

```bash
git clone https://github.com/lilyco-42/moss-edit-benchmark.git
cd moss-edit-benchmark
./deploy.sh
```

主机浏览器打开 `http://127.0.0.1:7860`。远程 GPU 主机推荐把端口转发回自己的电脑：

```bash
ssh -N -L 7860:127.0.0.1:7860 user@gpu-host
```

然后在自己电脑打开同一个地址。默认只有本机可连；可设置 `MOSS_WEB_PASSWORD` 启用网页登录。**不要把原生 ComfyUI 端口公开到互联网**。若要多人使用，在网页前面配置 HTTPS 和限流，不把访客输入传到公开 Colab 或网盘。

## 国内网络：模型下载换源

默认使用 Hugging Face 官方源。若下载慢，初次启动或之后重启都可以指定一个 Hugging Face 兼容的 HTTPS 镜像。例如 [HF-Mirror](https://hf-mirror.com/) 是第三方镜像：

```bash
MOSS_HF_ENDPOINT=https://hf-mirror.com ./deploy.sh
```

`HF_ENDPOINT` 也可用，专用变量 `MOSS_HF_ENDPOINT` 优先。用单容器时传入 `-e MOSS_HF_ENDPOINT=https://hf-mirror.com`。Compose 已持久化缓存；换源不会让已校验的文件重下。下载仍核对固定版本、文件大小和 SHA-256；不匹配不加载，不会自动转回其他线路，不会发送登录令牌或绕过受限模型。日志会打印选中的入口。个别镜像可能不提供指定版本，或把大文件重定向到其存储，速度以你的算力节点为准。此开关只换模型权重源，不换 Docker、GitHub 或 pip 的源。

若所在平台有自己的权重仓库，也可以保持文件名目录不变预填 Docker 权重卷，在校验通过后用 `MOSS_OFFLINE=1 ./deploy.sh` 离线使用已有权重。

## 网页里怎么选

- **SFT 30 步**：构图、画风定稿的起点。河边测试中更偏低饱和、柔边和水彩纸感。
- **DMD 8 步**：找构图和试提示词更快。在已测 L4 文生图任务中，三对样本的服务端耗时倍率中位数为 3.68×，不等同于图生图提速。
- **局部编辑**：上传原图、指定编辑区，能用参考图时可一起提供。遮罩应为灰度图，白色是允许更改的地方，黑色是保护区。遮罩外不变是像素指标，并不表示角色、姿势和衣服一定都画对。
- 测试图片可以先生成 768×512。对照同一个提示词时固定种子，再切换两种预设。

## 运行与迁移

```bash
docker compose ps
docker compose logs -f
docker compose down
```

`down` 默认保留权重卷；不要用 `down -v`，除非确实要删除卷。换主机可以重新下载公开权重；需要带走已有权重或输出时，先备份对应的 Docker 卷。不要把凭据或私人的参考图写进镜像、Git 或日志。

### 平台只接受一个镜像

仓库也提供 `standalone` 镜像构建目标。可先在支持 Docker 的机器上构建，再推到自己有权限的镜像仓库供平台拉取。此方式不需要在 GPU 容器里再运行 Docker。

```bash
docker build -f deployment/Dockerfile --target standalone -t moss-studio:local .
read -rsp 'MOSS 网页密码: ' MOSS_WEB_PASSWORD; echo
export MOSS_WEB_PASSWORD
docker run --rm --gpus all -p 127.0.0.1:7860:7860 \
  -v moss-studio-data:/data -e MOSS_WEB_PASSWORD moss-studio:local
unset MOSS_WEB_PASSWORD
```

平台模板配置：传入镜像、选择 NVIDIA GPU，将持久卷挂到 `/data`，用秘密变量设置 `MOSS_WEB_PASSWORD`，只代理网页端口 7860。独立镜像要求密码，默认用户名 `moss`，原生 ComfyUI 只在容器内监听。平台的 HTTP 代理需采用 HTTPS；首次下载可直接看容器日志。纯 Notebook 平台不能直接运行这个 Compose。参考 [Docker 的 GPU Compose 指南](https://docs.docker.com/compose/how-tos/gpu-support/)。

## 排查

| 现象 | 看这里 |
| --- | --- |
| 页面打不开 | 查看 `docker compose ps` 和日志；首次下载没完成时模型服务还不会就绪。确认 7860 没有被别的服务占用。 |
| 没检测到显卡 | 先在宿主机运行 `nvidia-smi`，再检查 NVIDIA Container Toolkit 是否已让 Docker 获得 GPU。 |
| 权重下载不动 | 检查主机访问 Hugging Face 的网络和可用磁盘；保留卷后重试，不需要清整套模型。 |
| CUDA 显存不足 | 先降分辨率，不并行生成；更换显卡再试。 |
| 想接入第五款动漫 LoRA | 先合法获准下载官方权重。该权重不会随启动包自动下载。 |

**验证边界：** Compose 配置、前端脚本语法、18 项本机测试通过。网页测试使用模拟 GPU 后端，验证两个文生图预设、遮罩编辑的像素保护、PNG 下载和认证；新容器未执行真实 GPU 推理。旧 Colab 基准验证的是原模型与采样配置。
