# ===================================
# A股自选股智能分析系统 - Docker 镜像
# ===================================
# 多阶段构建：前端打包 + 后端运行

FROM node:24-slim AS web-builder

WORKDIR /app/apps/dsa-web

COPY apps/dsa-web/package.json apps/dsa-web/package-lock.json ./
RUN npm ci

COPY apps/dsa-web/ ./
RUN npm run build

# Use Trixie (glibc 2.41) to support longbridge 5.x manylinux_2_39 wheels
FROM python:3.14-slim

# 设置工作目录
WORKDIR /app

# 设置时区为上海
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# 安装系统依赖（wkhtmltopdf 含 wkhtmltoimage，用于 Markdown 转图片 Issue #289）
# wkhtmltopdf 已从 Debian 仓库移除，从 GitHub 下载 .deb 包安装
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    curl \
    git \
    gosu \
    fontconfig \
    libjpeg62-turbo \
    libxrender1 \
    libxext6 \
    xfonts-75dpi \
    xfonts-base \
    wget \
    && DEB_ARCH="$(dpkg --print-architecture)" \
    && case "$DEB_ARCH" in amd64|arm64) ;; *) echo "Unsupported architecture for wkhtmltopdf: $DEB_ARCH" >&2; exit 1 ;; esac \
    && wget -q -O /tmp/wkhtmltox.deb "https://github.com/wkhtmltopdf/packaging/releases/download/0.12.6.1-3/wkhtmltox_0.12.6.1-3.bookworm_${DEB_ARCH}.deb" \
    && dpkg -i /tmp/wkhtmltox.deb \
    && rm /tmp/wkhtmltox.deb \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# 创建非 root 用户 (UID 1000)
RUN groupadd -g 1000 dsa && \
    useradd -u 1000 -g dsa -m dsa

# 复制依赖文件
COPY pyproject.toml uv.lock ./

# 安装 Python 依赖
RUN python -m pip install --no-cache-dir uv==0.13.12 \
    && UV_PROJECT_ENVIRONMENT=/opt/sloth-venv uv sync --locked --no-cache --python 3.14
ENV PATH="/opt/sloth-venv/bin:$PATH"

# 复制应用代码
COPY *.py ./
COPY api/ ./api/
COPY ai_stock/stock_data/ ./data_provider/
#COPY ai_stock/ ./src/
COPY ai_stock/ ./ai_stock/
COPY strategies/ ./strategies/
COPY --from=web-builder /app/temps/static ./temps/static/
COPY docker/entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# 确保数据目录存在并授权给 non-root 用户
RUN mkdir -p /app/data /app/logs /app/reports && \
    chown -R dsa:dsa /app && \
    chmod +x /usr/local/bin/docker-entrypoint.sh

# 设置环境变量默认值
ENV PYTHONUNBUFFERED=1
ENV LOG_DIR=/app/logs
ENV DATABASE_PATH=/app/data/stock_analysis.db
# Web/API service
ENV WEBUI_HOST=0.0.0.0
ENV API_PORT=8000

# 暴露 API 端口
EXPOSE 8000

# 数据卷（持久化数据）
VOLUME ["/app/data", "/app/logs", "/app/reports"]

# 健康检查（FastAPI 模式）
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || curl -f http://localhost:8000/health \
    || python -c "import sys; sys.exit(0)"

# 启动入口先修复 bind mount 目录权限，再降权为 dsa 执行应用；
# 文档化 docker-compose exec 命令需显式使用 -u dsa，避免手动进程写入 root-owned 文件。
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]

# 默认命令（可被覆盖）
CMD ["python", "main.py", "--schedule"]
