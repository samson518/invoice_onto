FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl unzip ca-certificates fuse3 \
    && curl -fsSL https://rclone.org/install.sh | bash \
    && apt-get purge -y curl unzip \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir fastapi uvicorn

COPY sandbox_agent.py /app/sandbox_agent.py

RUN useradd -m -u 1000 agent
WORKDIR /app
EXPOSE 8080

CMD ["uvicorn", "sandbox_agent:app", "--host", "0.0.0.0", "--port", "8080"]
