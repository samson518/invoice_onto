FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    fuse3 rclone ca-certificates gosu bubblewrap \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY sandbox_agent/ ./sandbox_agent/
RUN pip install --no-cache-dir .

RUN useradd -m -u 1000 agent && \
    mkdir -p /sandbox_workspace && \
    chown 1000:1000 /sandbox_workspace && \
    chown -R agent:agent /home/agent

COPY sandbox_agent/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8080
ENTRYPOINT ["/entrypoint.sh"]
