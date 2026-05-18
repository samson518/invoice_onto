-- agent_demo 数据库初始化脚本
-- 基于 Docker PostgreSQL 18 实际表结构生成
-- 用法: docker exec postgres psql -U myuser -d postgres -f /docker-entrypoint-initdb.d/init_agent_demo.sql
--       （PostgreSQL 初始化脚本必须在 postgres 默认库中执行）

-- 创建数据库（如果不存在）
SELECT 'CREATE DATABASE agent_demo'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'agent_demo')\gexec

-- 切换到目标数据库（后续语句在该库中执行）
\c agent_demo


CREATE TABLE IF NOT EXISTS sandbox_mappings (
    id              SERIAL PRIMARY KEY,
    alert_id        VARCHAR(20),
    thread_id       VARCHAR(64) NOT NULL,
    user_id         VARCHAR(64) NOT NULL DEFAULT 'default',
    container_id    VARCHAR(128),
    container_addr  VARCHAR(256),
    sandbox_secret  VARCHAR(128),
    network_id      VARCHAR(128),
    status          VARCHAR(16) NOT NULL DEFAULT 'active',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    destroyed_at    TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_sandbox_thread ON sandbox_mappings(thread_id);
CREATE INDEX IF NOT EXISTS idx_sandbox_status ON sandbox_mappings(status);
