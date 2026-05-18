#!/bin/bash
set -e

SANDBOX_DIR="/sandbox_workspace"
SKILLS_DIR="/sandbox_skills"
RC_ADDR="${RCLONE_RC_ADDR:-127.0.0.1:5572}"
RCLONE_PROVIDER="${RCLONE_PROVIDER:-Minio}"
RCLONE_CONF="/tmp/rclone.conf"

mkdir -p "$SANDBOX_DIR" "$SKILLS_DIR"

# S3 挂载（挂载到沙箱工作区）
if [ -n "${AWS_ACCESS_KEY_ID:-}" ] && [ -n "${S3_ENDPOINT:-}" ]; then
    cat > "$RCLONE_CONF" <<EOF
[sts-backend]
type = s3
provider = ${RCLONE_PROVIDER}
env_auth = false
access_key_id = ${AWS_ACCESS_KEY_ID}
secret_access_key = ${AWS_SECRET_ACCESS_KEY}
session_token = ${AWS_SESSION_TOKEN}
endpoint = ${S3_ENDPOINT}
no_check_bucket = true
EOF

    echo "user_allow_other" >> /etc/fuse.conf

    rclone mount sts-backend:${S3_BUCKET:-agent-sandboxes}/${S3_PREFIX} "$SANDBOX_DIR" \
        --config "$RCLONE_CONF" \
        --vfs-cache-mode full \
        --vfs-cache-max-size 500M \
        --vfs-write-wait 0s \
        --uid 1000 --gid 1000 \
        --allow-other \
        --rc --rc-addr "${RC_ADDR}" --rc-no-auth \
        --no-check-certificate &

    for i in $(seq 1 30); do
        if mountpoint -q "$SANDBOX_DIR" 2>/dev/null; then
            break
        fi
        sleep 0.5
    done

    if ! mountpoint -q "$SANDBOX_DIR" 2>/dev/null; then
        echo "WARNING: rclone mount not ready, continuing without mount"
    fi

    # Skills S3 挂载（只读，挂载 skills/ 前缀到 /sandbox_skills）
    rclone mount sts-backend:${S3_BUCKET:-agent-sandboxes}/skills/ "$SKILLS_DIR" \
        --config "$RCLONE_CONF" \
        --vfs-cache-mode full \
        --vfs-cache-max-size 100M \
        --read-only \
        --uid 1000 --gid 1000 \
        --allow-other \
        --no-check-certificate &

    for i in $(seq 1 15); do
        if mountpoint -q "$SKILLS_DIR" 2>/dev/null; then
            break
        fi
        sleep 0.5
    done

    if mountpoint -q "$SKILLS_DIR" 2>/dev/null; then
        echo "Skills rclone mount ready at $SKILLS_DIR"
    else
        echo "WARNING: Skills rclone mount not ready, continuing without skills mount"
    fi
fi

# bwrap 构建沙箱环境：S3 挂载为工作空间，系统目录只读，/home/agent 只读
WORKSPACE_DIR="${SANDBOX_WORKSPACE_DIR:-/workspace}"

BWRAP_ARGS=(
    --bind "$SANDBOX_DIR" "$WORKSPACE_DIR"
    --ro-bind "$SKILLS_DIR" /skills
    --ro-bind /usr /usr
    --ro-bind /lib /lib
    --ro-bind /bin /bin
    --ro-bind /etc /etc
    --ro-bind /home/agent /home/agent
    --proc /proc
    --dev /dev
    --tmpfs /tmp
    --chdir "$WORKSPACE_DIR"
)
[ -d /lib64 ] && BWRAP_ARGS+=(--ro-bind /lib64 /lib64)
[ -d /sbin ]  && BWRAP_ARGS+=(--ro-bind /sbin /sbin)

exec bwrap "${BWRAP_ARGS[@]}" -- \
    /usr/sbin/gosu agent uvicorn sandbox_agent.app:app \
        --host 0.0.0.0 --port 8080 --workers 1
