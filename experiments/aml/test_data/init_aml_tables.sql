-- ============================================================
-- AML 验证数据 — 数据库表结构 v3 (PostgreSQL)
-- 用于 agent_demo 项目反洗钱场景验证
--
-- 设计理念:
--   transaction 是裸交易事实，不含任何判断
--   alert 是规则引擎的产出，是"可疑"信号
--   alert_detail 是触发规则的最小证据交易集
--   大模型拿到 alert 后，结合 customer 画像 + 交易网络做二次分析
--
-- 表清单:
--   aml_customer       客户画像（人/企业通用）
--   aml_account        账户信息
--   aml_transaction    纯交易流水（裸事实）
--   aml_alert          规则引擎警报
--   aml_alert_detail   警报-交易关联（最小证据集）
-- ============================================================

DROP TABLE IF EXISTS aml_alert_detail;
DROP TABLE IF EXISTS aml_alert;
DROP TABLE IF EXISTS aml_transaction;
DROP TABLE IF EXISTS aml_account;
DROP TABLE IF EXISTS aml_customer;

-- ============================================================
-- 1. 客户画像
-- ============================================================
CREATE TABLE aml_customer (
    customer_id         VARCHAR(20)  PRIMARY KEY,
    customer_name       VARCHAR(100) NOT NULL,
    entity_type         VARCHAR(20)  NOT NULL,  -- INDIVIDUAL / ENTERPRISE

    -- 通用字段
    id_number           VARCHAR(50),            -- 身份证号(个人) / 统一社会信用代码(企业)
    phone               VARCHAR(30),
    address             TEXT,
    risk_level          VARCHAR(10)  DEFAULT 'LOW',  -- LOW / MEDIUM / HIGH

    -- 个人字段 (entity_type = INDIVIDUAL 时有值)
    occupation          VARCHAR(50),            -- 职业
    employer            VARCHAR(100),           -- 工作单位
    monthly_income      NUMERIC(12,2),          -- 月收入(元)

    -- 企业字段 (entity_type = ENTERPRISE 时有值)
    industry            VARCHAR(50),            -- 行业
    business_scope      TEXT,                   -- 经营范围（完整描述）
    registered_capital  NUMERIC(14,2),          -- 注册资本(元)
    establishment_date  DATE,                   -- 成立日期
    operating_status    VARCHAR(20),            -- ACTIVE / SUSPENDED / CANCELLED
    is_shell_company    BOOLEAN     DEFAULT FALSE,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- 2. 账户信息
-- ============================================================
CREATE TABLE aml_account (
    account_id          VARCHAR(20)  PRIMARY KEY,
    customer_id         VARCHAR(20)  NOT NULL REFERENCES aml_customer(customer_id),
    account_type        VARCHAR(20)  NOT NULL,  -- DEBIT / CREDIT / CORPORATE
    open_date           DATE         NOT NULL,  -- 开户日期
    status              VARCHAR(20)  DEFAULT 'ACTIVE',  -- ACTIVE / FROZEN / CLOSED
    device_id           VARCHAR(50),            -- 常用设备指纹
    agent_id            VARCHAR(50),            -- 开户代理人（代办开户时记录）
    daily_avg_balance   NUMERIC(14,2),          -- 日均余额(元)
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- 3. 交易流水（纯事实，不含任何判断字段）
-- ============================================================
CREATE TABLE aml_transaction (
    tx_id               VARCHAR(20)  PRIMARY KEY,
    from_account        VARCHAR(20)  NOT NULL,  -- 付款账户（ATM取现时 from=to）
    to_account          VARCHAR(20)  NOT NULL,  -- 收款账户
    amount              NUMERIC(14,2) NOT NULL, -- 交易金额(元)
    tx_time             TIMESTAMPTZ  NOT NULL,  -- 交易时间
    channel             VARCHAR(20)  NOT NULL,  -- MOBILE / ONLINE / ATM / COUNTER
    ip_address          VARCHAR(50),            -- 操作IP（ATM/柜台为NULL）
    device_id           VARCHAR(50),            -- 操作设备
    usage               VARCHAR(200),           -- 交易用途/摘要
    balance_after       NUMERIC(14,2),          -- 交易后余额（部分交易可能无法获取）
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_tx_from_account ON aml_transaction(from_account);
CREATE INDEX idx_tx_to_account ON aml_transaction(to_account);
CREATE INDEX idx_tx_time ON aml_transaction(tx_time);

-- ============================================================
-- 4. 规则引擎警报
-- ============================================================
CREATE TABLE aml_alert (
    alert_id            VARCHAR(20)  PRIMARY KEY,
    Case_states         VARCHAR(20) ,           --案例类型（地下钱庄、电信诈骗、其他）
    rule_id             VARCHAR(30)  NOT NULL,  -- 规则编号（如 R001, R002...）
    rule_name           VARCHAR(100) NOT NULL,  -- 规则名称（如 "贴线交易"）
    alert_level         VARCHAR(20)  NOT NULL,  -- INFO / WARNING / CRITICAL
    detection_window    VARCHAR(20)  NOT NULL,  -- realtime / 1d / 7d / 30d
    alert_time          TIMESTAMPTZ  NOT NULL,  -- 警报触发时间 >= max(关联交易的tx_time)
    alert_description   TEXT,                    -- 规则引擎的描述（触发条件的文字说明）
    status              VARCHAR(20)  DEFAULT 'NEW',  -- NEW / REVIEWING / CONFIRMED / DISMISSED
    reviewed_by         VARCHAR(50),            -- 审核人（大模型或人工）
    review_note         TEXT,                   -- 审核意见
    reviewed_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_alert_status ON aml_alert(status);
CREATE INDEX idx_alert_rule ON aml_alert(rule_id);

-- ============================================================
-- 5. 警报-交易关联（最小证据集）
--    只存触发规则所需的证据交易，不是全量
-- ============================================================
CREATE TABLE aml_alert_detail (
    id                  SERIAL       PRIMARY KEY,
    alert_id            VARCHAR(20)  NOT NULL REFERENCES aml_alert(alert_id),
    tx_id               VARCHAR(20)  NOT NULL REFERENCES aml_transaction(tx_id),
    role                VARCHAR(30)  NOT NULL,  -- EVIDENCE（触发证据）/ CONTEXT（上下文）
    note                TEXT,                    -- 这笔交易在警报中的角色说明
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_alert_detail_alert ON aml_alert_detail(alert_id);
CREATE INDEX idx_alert_detail_tx ON aml_alert_detail(tx_id);
