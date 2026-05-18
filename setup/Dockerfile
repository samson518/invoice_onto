FROM python:3.12-slim-bookworm

# 安装 Node.js 22
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gnupg ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

# 安装 uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Python 依赖层（缓存友好）
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

# Node 依赖层（缓存友好）
COPY web/package.json web/package-lock.json ./web/
RUN cd web && npm ci

# 源码
COPY src/ ./src/
COPY web/ ./web/
COPY skills/ ./skills/

# 入口脚本
COPY setup/docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod +x ./docker-entrypoint.sh

# 确保静态资源目录存在（避免 FastAPI static mount 启动报错）
RUN mkdir -p web/dist web/public

EXPOSE 8000 5173

CMD ["./docker-entrypoint.sh"]
