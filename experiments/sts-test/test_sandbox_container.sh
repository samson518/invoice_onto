#!/usr/bin/env bash
#
# 沙箱容器独立验证脚本（chroot 方案）
# 构建 sandbox-agent 镜像，启动容器加入已有 Docker 网络（与 RustFS 同网段），
# 逐项测试所有 HTTP 端点，重点验证 chroot 路径一致性。
#
# 用法: bash scripts/test_sandbox_container.sh
#

set -euo pipefail

IMAGE="sandbox-agent:latest"
CONTAINER_NAME="sandbox-test-$$"
HOST_PORT=18080
NETWORK="compose_agent-networks"
SECRET="test-secret-12345"
S3_ENDPOINT="http://localhost:9000"
S3_BUCKET="agent-sandboxes"
USER_ID="test-user"
THREAD_ID="test-thread"
WORKSPACE="/workspace"
LOG_FILE="/tmp/sandbox_container_test.log"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

PASS=0
FAIL=0
ISSUES=()

log() { echo "$@" | tee -a "$LOG_FILE"; }
pass() { PASS=$((PASS+1)); log "${GREEN}  ✅ PASS${NC}: $1"; }
fail() { FAIL=$((FAIL+1)); log "${RED}  ❌ FAIL${NC}: $1"; ISSUES+=("$1"); }
warn() { log "${YELLOW}  ⚠ WARN${NC}: $1"; }

cleanup() {
    log "清理容器..."
    docker rm -f "$CONTAINER_NAME" 2>/dev/null || true
}
trap cleanup EXIT

# ======== 初始化 ========

: > "$LOG_FILE"
log "============================================"
log "沙箱容器独立验证 (chroot 方案) $(date)"
log "日志文件: $LOG_FILE"
log "============================================"

# 1. 签发 STS 凭证
log ""
log "签发 STS 临时凭证..."
STS_JSON=$(PYTHONPATH=src uv run python -c "
from agent.sandbox.sts import issue_sts_credentials
import json
creds = issue_sts_credentials(
    endpoint='$S3_ENDPOINT',
    access_key='admin',
    secret_key='password123',
    bucket='$S3_BUCKET',
    user_id='$USER_ID',
)
print(json.dumps(creds))
")
STS_AK=$(echo "$STS_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['access_key_id'])")
STS_SK=$(echo "$STS_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['secret_access_key'])")
STS_TOKEN=$(echo "$STS_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['session_token'])")
log "STS AK: ${STS_AK:0:8}..."

# 2. 确保 bucket 存在
log ""
log "确保 bucket '$S3_BUCKET' 存在..."
uv run python -c "
import boto3
from botocore.client import Config
s3 = boto3.client('s3', endpoint_url='$S3_ENDPOINT',
    aws_access_key_id='admin', aws_secret_access_key='password123',
    config=Config(signature_version='s3v4'))
try:
    s3.head_bucket(Bucket='$S3_BUCKET')
    print('bucket 已存在')
except Exception:
    s3.create_bucket(Bucket='$S3_BUCKET')
    print('bucket 已创建')
" 2>&1 | tee -a "$LOG_FILE"

# 3. 构建镜像
log ""
log "构建 $IMAGE..."
cd /root/agent_demo/sandbox_agent
docker build --no-cache -t "$IMAGE" . >> "$LOG_FILE" 2>&1
pass "镜像构建成功"

# 4. 启动容器
log ""
log "启动容器 $CONTAINER_NAME (网络: $NETWORK)..."
docker run -d \
    --name "$CONTAINER_NAME" \
    --network "$NETWORK" \
    -p "${HOST_PORT}:8080" \
    -e SANDBOX_SECRET="$SECRET" \
    -e SANDBOX_WORKSPACE_DIR="$WORKSPACE" \
    -e AWS_ACCESS_KEY_ID="$STS_AK" \
    -e AWS_SECRET_ACCESS_KEY="$STS_SK" \
    -e AWS_SESSION_TOKEN="$STS_TOKEN" \
    -e S3_ENDPOINT="http://rustfs:9000" \
    -e S3_BUCKET="$S3_BUCKET" \
    -e S3_PREFIX="users/${USER_ID}/tasks/${THREAD_ID}/" \
    -e RCLONE_PROVIDER="Minio" \
    --cap-add SYS_ADMIN \
    --cap-add SETUID \
    --cap-add SETGID \
    --device /dev/fuse \
    "$IMAGE" >> "$LOG_FILE" 2>&1

sleep 3

STATUS=$(docker inspect "$CONTAINER_NAME" --format '{{.State.Status}}' 2>/dev/null || echo "gone")
if [ "$STATUS" != "running" ]; then
    fail "容器未运行 (status=$STATUS)"
    docker logs "$CONTAINER_NAME" 2>&1 | tail -30 | tee -a "$LOG_FILE"
    exit 1
fi
pass "容器运行中"

# 5. 等待 HTTP 就绪
BASE="http://127.0.0.1:${HOST_PORT}"
AUTH="Authorization: Bearer ${SECRET}"
log "等待 HTTP 服务就绪 ($BASE)..."
READY=false
for i in $(seq 1 30); do
    if curl -sf --connect-timeout 1 --max-time 3 -H "$AUTH" "$BASE/health" >/dev/null 2>&1; then
        log "服务就绪 (等待 ${i}s)"
        READY=true
        break
    fi
    sleep 1
done
if [ "$READY" != "true" ]; then
    fail "HTTP 服务未就绪（超时30s）"
    docker logs "$CONTAINER_NAME" 2>&1 | tail -30 | tee -a "$LOG_FILE"
    exit 1
fi

# 辅助函数（带超时）
api_get() {
    curl -sf --connect-timeout 3 --max-time 10 -H "$AUTH" "$BASE$1" 2>/dev/null || echo ""
}
api_post() {
    curl -sf --connect-timeout 3 --max-time 10 -H "$AUTH" -H "Content-Type: application/json" -d "$2" "$BASE$1" 2>/dev/null || echo ""
}

# ======== 基础功能测试 ========

log ""
log "--- 1. Health Check ---"
RESP=$(api_get "/health")
if echo "$RESP" | grep -q '"ok"'; then
    pass "/health 返回正常"
else
    fail "/health 返回异常: $RESP"
fi

log ""
log "--- 2. Write File ---"
RESP=$(api_post "/write" '{"file_path":"hello.txt","content":"Hello Sandbox!"}')
if echo "$RESP" | grep -q "hello.txt"; then
    pass "写入 hello.txt 成功"
else
    fail "写入 hello.txt 失败: $RESP"
fi

log ""
log "--- 3. Read File ---"
RESP=$(api_post "/read" '{"file_path":"hello.txt"}')
if echo "$RESP" | grep -q "Hello Sandbox"; then
    pass "读取 hello.txt 成功"
else
    fail "读取 hello.txt 失败: $RESP"
fi

log ""
log "--- 4. Edit File ---"
RESP=$(api_post "/edit" '{"file_path":"hello.txt","old_string":"Hello","new_string":"Hi"}')
if echo "$RESP" | grep -q '"count"'; then
    pass "编辑 hello.txt 成功"
else
    fail "编辑 hello.txt 失败: $RESP"
fi

RESP=$(api_post "/read" '{"file_path":"hello.txt"}')
if echo "$RESP" | grep -q "Hi Sandbox"; then
    pass "编辑内容验证通过"
else
    fail "编辑内容验证失败: $RESP"
fi

log ""
log "--- 5. List Directory ---"
RESP=$(api_post "/ls" '{"path":"/"}')
if echo "$RESP" | grep -q "hello.txt"; then
    pass "列目录包含 hello.txt"
else
    fail "列目录未找到 hello.txt: $RESP"
fi

log ""
log "--- 6. Execute Command ---"
RESP=$(api_post "/execute" '{"command":"echo test-output && whoami && pwd"}')
if echo "$RESP" | grep -q "test-output" && echo "$RESP" | grep -q "agent"; then
    pass "命令执行成功 (whoami=agent)"
else
    fail "命令执行失败: $RESP"
fi

log ""
log "--- 7. Grep ---"
RESP=$(api_post "/grep" '{"pattern":"Sandbox","path":"/"}')
if echo "$RESP" | grep -q "hello.txt"; then
    pass "grep 搜索到 hello.txt"
else
    fail "grep 未搜到结果: $RESP"
fi

log ""
log "--- 8. Glob ---"
RESP=$(api_post "/glob" '{"pattern":"*.txt","path":"/"}')
if echo "$RESP" | grep -q "hello.txt"; then
    pass "glob 匹配到 hello.txt"
else
    fail "glob 未匹配: $RESP"
fi

log ""
log "--- 9. Write + Execute Python ---"
RESP=$(api_post "/write" '{"file_path":"calc.py","content":"print(2+3)\n"}')
RESP=$(api_post "/execute" '{"command":"python3 /workspace/calc.py"}')
if echo "$RESP" | grep -q "5"; then
    pass "Python 代码执行成功 (2+3=5)"
else
    fail "Python 代码执行失败: $RESP"
fi

log ""
log "--- 10. Auth 验证 ---"
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 3 --max-time 5 "$BASE/health" -H "Authorization: Bearer wrong-secret")
if [ "$HTTP_CODE" = "403" ]; then
    pass "错误 Secret 被拒绝 (HTTP $HTTP_CODE)"
else
    fail "错误 Secret 未被拒绝 (HTTP $HTTP_CODE)"
fi

# ======== chroot 路径一致性验证（核心） ========

log ""
log "--- 11. chroot 路径一致性 (核心验证) ---"

# 11a. execute 中 ls /workspace 应该看到通过 API 写入的文件
RESP=$(api_post "/execute" '{"command":"ls /workspace"}')
if echo "$RESP" | grep -q "hello.txt"; then
    pass "execute ls /workspace 看到 API 写入的 hello.txt"
else
    fail "execute ls /workspace 未看到 hello.txt: $RESP"
fi

# 11b. 通过 tool 写入文件，execute 用绝对路径访问
RESP=$(api_post "/write" '{"file_path":"data.csv","content":"name,age\nAlice,30\nBob,25\n"}')
RESP=$(api_post "/execute" '{"command":"cat /workspace/data.csv"}')
if echo "$RESP" | grep -q "Alice"; then
    pass "tool 写入文件 + execute 绝对路径 /workspace/ 访问一致"
else
    fail "execute 绝对路径访问失败: $RESP"
fi

# 11c. Python 脚本用绝对路径读文件
RESP=$(api_post "/write" '{"file_path":"read_csv.py","content":"import csv\nwith open(\"/workspace/data.csv\") as f:\n    r = csv.reader(f)\n    for row in r:\n        print(\",\".join(row))\n"}')
RESP=$(api_post "/execute" '{"command":"python3 /workspace/read_csv.py"}')
if echo "$RESP" | grep -q "Alice,30"; then
    pass "Python 脚本从 /workspace/ 读取文件成功"
else
    fail "Python 脚本读取 /workspace/ 文件失败: $RESP"
fi

# 11d. execute 在 /workspace 目录执行命令，find 定位文件
RESP=$(api_post "/execute" '{"command":"find /workspace -maxdepth 1 -name \"*.csv\" -type f"}')
if echo "$RESP" | grep -q "data.csv"; then
    pass "find 定位到 /workspace/data.csv"
else
    fail "find 未找到文件: $RESP"
fi

# 11e. 验证 API 层 /home 访问被白名单拒绝
HOME_RESP=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 3 --max-time 5 \
    -H "$AUTH" -H "Content-Type: application/json" \
    -d '{"path":"/home"}' "$BASE/ls")
if [ "$HOME_RESP" = "400" ]; then
    pass "API ls /home 被白名单拒绝 (HTTP 400)"
else
    fail "API ls /home 未被拒绝 (HTTP $HOME_RESP)"
fi

# 11f. 路径遍历防护
TRAVERSAL_RESP=$(curl -s --connect-timeout 3 --max-time 10 -H "$AUTH" -H "Content-Type: application/json" \
    -d '{"file_path":"../../../etc/passwd"}' "$BASE/read" 2>/dev/null || echo "")
if echo "$TRAVERSAL_RESP" | grep -qi "error\|denied\|traversal"; then
    pass "路径遍历被拦截"
else
    # 即使返回空也检查 HTTP 状态码（400 表示已拦截）
    TRAVERSAL_CODE=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 3 --max-time 5 \
        -H "$AUTH" -H "Content-Type: application/json" \
        -d '{"file_path":"../../../etc/passwd"}' "$BASE/read")
    if [ "$TRAVERSAL_CODE" = "400" ]; then
        pass "路径遍历被拦截 (HTTP 400)"
    else
        fail "路径遍历未被拦截: HTTP $TRAVERSAL_CODE, body=$TRAVERSAL_RESP"
    fi
fi

# 容器日志检查
log ""
log "--- 容器日志检查 ---"
CONTAINER_LOGS=$(docker logs "$CONTAINER_NAME" 2>&1)
if echo "$CONTAINER_LOGS" | grep -qi "WARNING: rclone mount not ready"; then
    warn "rclone mount 未就绪（S3 连接问题，非致命）"
elif echo "$CONTAINER_LOGS" | grep -q "rclone"; then
    pass "rclone mount 正常"
else
    warn "未检测到 rclone 相关日志"
fi

# ======== 汇总 ========

log ""
log "============================================"
log "测试结果: ✅ $PASS 通过, ❌ $FAIL 失败"
if [ ${#ISSUES[@]} -gt 0 ]; then
    log "失败项:"
    for issue in "${ISSUES[@]}"; do
        log "  - $issue"
    done
fi
log "完整日志: $LOG_FILE"
log "============================================"

if [ $FAIL -gt 0 ]; then
    log ""
    log "容器日志 (最后 30 行):"
    docker logs "$CONTAINER_NAME" 2>&1 | tail -30 | tee -a "$LOG_FILE"
    exit 1
fi

exit 0
