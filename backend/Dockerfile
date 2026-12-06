# === 基础镜像:Python 3.10 + 系统依赖 ===
FROM python:3.10.12-slim AS base

# 构建期源加速:国内网络直连 deb.debian.org / pypi.org 常常只有几十 KB/s。
# 需要走官方源时:docker build --build-arg APT_MIRROR=deb.debian.org \
#                              --build-arg PIP_INDEX_URL=https://pypi.org/simple ...
ARG APT_MIRROR=mirrors.aliyun.com
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV PIP_INDEX_URL=${PIP_INDEX_URL} \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
        sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    fi && \
    apt-get update && apt-get install -y --no-install-recommends \
    libgeos-dev libproj-dev proj-bin libgdal-dev gdal-bin \
    libpq-dev gcc g++ curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 依赖分层(利用 Docker 缓存)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# 开发模式:uvicorn + reload
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# === AI 推理镜像:在 base 上叠加 PyTorch / mmseg(加载 .pth 推理) ===
# 注:课程侧使用本课设在公开 LoveDA 上独立训出的 ConvNeXt-B + UPerNet 权重。
# GPU 不可用时 MODEL_VARIANT 设为 mock 或 cpu,deploy.gpu 段在 compose 中注释。
FROM base AS inference

# torch + mmseg 在 requirements-gpu.txt 中(体积大,单独分层)
COPY requirements-gpu.txt .
# 注意: || 吞掉安装失败继续构建 —— B 构建后必须检查日志;
# 若 GPU 依赖未装上,运行时须显式覆盖 MODEL_VARIANT=mock(compose inference 服务加 environment),
# 否则 loveda 分支 import mmseg 会在首次 /infer 时才报错
RUN pip install --no-cache-dir -r requirements-gpu.txt || \
    echo "[WARN] GPU 依赖安装失败,回退 CPU/mock 模式"

ENV MODEL_CONFIG=/app/models/loveda_convnext_base_upernet_768.py \
    MODEL_PATH=/app/models/convnext_base_loveda_best_mIoU.pth \
    MODEL_VARIANT=loveda

EXPOSE 8001
CMD ["uvicorn", "app.inference.server:app", "--host", "0.0.0.0", "--port", "8001"]
