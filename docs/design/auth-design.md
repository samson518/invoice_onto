# 用户认证鉴权方案设计

> 版本: v0.2 (概念设计) | 日期: 2026-04-27
> v0.2 变更：沙箱鉴权改为 Ephemeral Secret + NetworkPolicy（不再 JWT 透传），
> 增加完整架构图，明确两段信任关系

---

## 一、OAuth 2.0 / OIDC 基础概念

### 1.1 一句话理解

OAuth 2.0 的本质是：让用户用自己在别处的账号来授权你的应用访问他的信息，而不需要把密码告诉你的应用。

OIDC（OpenID Connect）是 OAuth 2.0 的扩展，在授权的基础上增加了身份认证层（"我是谁？"）。

### 1.2 参与角色

| 角色 | 说明 | 本项目对应 |
|------|------|-----------|
| Resource Owner | 拥有数据的人 | 企业员工（张三） |
| Client | 需要访问数据的应用 | Agent 平台（FastAPI 后端） |
| Authorization Server (IdP) | 签发 Token 的服务器 | 企业微信 / Keycloak / 私有 IdP |
| Resource Server | 存储用户数据的服务器 | 企业通讯录 / 用户目录 |

### 1.3 授权码模式完整时序

```mermaid
sequenceDiagram
    participant Browser as 用户浏览器(Chrome)
    participant Frontend as 前端(React)
    participant Backend as 后端(FastAPI)
    participant IdP as 认证服务器(IdP)

    Browser->>Frontend: 1. 点击"登录"
    Frontend->>Browser: 2. 跳转到 IdP 授权页面(302重定向)
    Note over Browser: Chrome 地址栏变为 IdP 的 URL
    
    Browser->>IdP: 3. 用户在 IdP 页面上登录(扫码/密码)
    IdP->>IdP: 验证用户身份
    
    IdP->>Browser: 4. 返回 302 重定向
    Note over Browser: Location: https://你的域名/auth/callback?code=ABC123
    
    Browser->>Backend: 5. Chrome 自动跟随 302<br/>GET /auth/callback?code=ABC123
    
    Backend->>IdP: 6. 用 Code + client_secret 换 Token(后端到IdP的直连)
    IdP->>Backend: 7. 返回 Access Token + ID Token + 用户信息
    
    Backend->>Backend: 8. 签发自己的 JWT, 通过 Cookie 返回
    Backend->>Browser: 9. Set-Cookie + 302 到前端首页
    
    Note over Browser: 后续所有请求, 浏览器自动携带 Cookie
    Browser->>Backend: 10. 业务请求(携带 JWT Cookie)
    Backend->>Backend: 11. 本地验证 JWT 签名(不访问 IdP)
```

### 1.4 回调机制详解

OAuth 回调不是 IdP 主动推数据给你的应用，而是通过浏览器 302 重定向完成的：

1. 用户点击登录 → 你的前端/后端返回 302，让浏览器跳转到 IdP
2. 用户在 IdP 上完成登录
3. IdP 返回 302，`Location` 指向你的回调地址，附带授权码（Code）
4. Chrome 自动跟随 302，向你的后端发起 GET /auth/callback?code=ABC123

**安全保障**：

| 安全层 | 机制 |
|--------|------|
| 回调地址白名单 | IdP 只允许重定向到你注册的 redirect_uri |
| Code 一次性 | 授权码只能使用一次，用完即废 |
| Code 短时效 | 通常 10 分钟过期 |
| client_secret | 换 Token 时需要，只有后端知道。Code 泄露没有 secret 也无用 |
| state 参数 | 发出和回调的 state 必须一致，防 CSRF |

### 1.5 IdP 应用注册

在使用 OAuth 之前，需要在 IdP 上注册你的应用：

```
应用名称：AI Agent 平台
Client ID：agent-platform（IdP 分配）
Client Secret：xxxx-yyyy-zzzz（只有后端知道）
回调地址：https://你的域名/auth/callback
权限范围：openid, profile
```

切换企业客户时，只需要改这里的配置（URL、client_id、client_secret），代码不变。

---

## 二、为什么需要签发自己的 JWT

### 2.1 IdP Token vs 自己的 JWT

| | IdP 的 Access Token | 自己签发的 JWT |
|---|---|---|
| 签发者 | 企业微信/Keycloak | 你的 FastAPI 后端 |
| 用途 | 调用 IdP API 获取用户信息 | 访问你自己的业务 API |
| 受众 | IdP 的资源服务器 | 你的 Agent 平台 |
| 有效期 | 通常 1-2 小时 | 自己控制（如 24 小时） |
| 可控性 | IdP 签发，改不了内容 | 想放什么字段都行 |
| 验证方式 | 需要找 IdP 或用 IdP 公钥 | 用自己的密钥本地验证 |

### 2.2 核心原因

**IdP 的 Token 解决"你是谁"，自己的 JWT 解决"在我这个系统里你能干什么"。**

自己签发的 JWT 可以包含业务相关的字段：

```json
{
  "user_id": "user_123",
  "name": "张三",
  "department": "风控部",
  "roles": ["analyst"],
  "permissions": ["sandbox:execute", "sandbox:write"],
  "exp": 1745300000
}
```

角色和权限是自己的业务逻辑，不应该依赖外部 IdP 管理。

---

## 三、后续请求的验证机制

### 3.1 JWT 签名验证原理

```
签发时：
  JWT = Header.Base64(Payload).HMAC-SHA256(Header.Payload, SECRET_KEY)

验证时：
  1. 取出 Header 和 Payload
  2. 用 SECRET_KEY 重新计算 HMAC-SHA256(Header.Payload)
  3. 与收到的签名比对
     一致 → Token 没被篡改 → 有效
     不一致 → Token 被改过 → 拒绝(401)
```

**关键：验证只需要密钥，不需要访问任何外部服务。纯本地计算，微秒级完成。**

### 3.2 每个请求的完整验证流程

```
浏览器发起请求 GET /agent/chat
  Cookie: token=eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyX2lkIjoiMTIzIn0.xxx

后端处理：
  1. 从 Cookie 取出 token
  2. 用 SECRET_KEY 验证签名 → 通过
  3. 解码 payload → 检查 exp（过期时间）→ 没过期
  4. 提取 user_id = "123"
  5. 把 user_id 注入到 session context
  6. 正常处理业务逻辑

整个过程：0 次网络请求，0 次 IdP 调用。
```

### 3.3 Token 过期处理

```
浏览器请求 → 后端验证 → 发现 exp 过期 → 返回 401

前端收到 401：
  方案 A：跳转登录页，重新走 OAuth 流程
  方案 B：用 refresh_token 静默刷新（后端自动完成，用户无感知）
```

### 3.4 各环节与 IdP 的关系

| 环节 | 是否涉及 IdP | 原因 |
|------|-------------|------|
| 用户登录 | 是 | IdP 验证用户身份 |
| 获取用户信息 | 是 | 从 IdP 拉取姓名、部门等 |
| **后续每个业务请求** | **否** | 本地密钥验证 JWT |
| Token 过期刷新 | 是（可选） | 用 refresh_token 换新 Token |
| 吊销用户访问 | 否 | 自己系统控制 |

---

## 四、整体鉴权架构

### 4.1 两段信任关系

用户认证和沙箱授权是两段独立的信任关系，不应混淆：

```
用户 ←──(JWT/Cookie)──→ Agent App ←──(Ephemeral Secret)──→ 沙箱
      第 1 段：用户身份                  第 2 段：服务授权
```

- **第 1 段**解决"你是谁"——由 OAuth/OIDC + 自签 JWT 完成
- **第 2 段**解决"请求是否来自合法的控制面"——由 Ephemeral Secret + 网络隔离完成
- 沙箱**不需要也不应该知道**用户身份

### 4.2 完整认证时序

```mermaid
sequenceDiagram
    participant Browser as 浏览器
    participant Nginx as Nginx(API Gateway)
    participant Backend as FastAPI后端
    participant IdP as IdP(企业微信/Keycloak)
    participant Sandbox as sandbox-agent

    Note over Browser,IdP: ====== 登录阶段 ======
    Browser->>IdP: 1. 跳转到 IdP 登录页
    IdP->>Browser: 2. 用户登录成功, 302 回调
    Browser->>Nginx: 3. GET /auth/callback?code=xxx
    Nginx->>Backend: 4. 转发到后端
    Backend->>IdP: 5. 用 Code 换 Token
    IdP->>Backend: 6. 返回用户信息(user_id, name)
    Backend->>Backend: 7. 签发自己的 JWT(含 user_id)
    Backend->>Browser: 8. Set-Cookie: jwt=xxx (HttpOnly)

    Note over Browser,Nginx: ====== 业务阶段 ======
    Browser->>Nginx: 9. POST /agent/chat (Cookie 携带 JWT)
    Nginx->>Nginx: 10. 验证 JWT 签名+过期
    Nginx->>Backend: 11. 转发请求(Header: X-User-Id)

    Note over Backend,Sandbox: ====== 沙箱调用阶段 ======
    Backend->>Backend: 12. 查找 thread_id → 容器映射 + SANDBOX_SECRET
    Backend->>Sandbox: 13. HTTP POST /execute<br/>Authorization: Bearer {secret}
    Sandbox->>Sandbox: 14. hmac.compare_digest(token, env.SANDBOX_SECRET)
    Sandbox->>Backend: 15. 返回执行结果
```

### 4.3 各层鉴权职责

| 层 | 鉴权方式 | 验证者 | 说明 |
|---|---------|--------|------|
| 用户 → Nginx | JWT（HttpOnly Cookie） | Nginx | 统一入口验证，拒绝无效 token |
| Nginx → Backend | 信任（同内网） | 无 | Nginx 已验证 JWT，后端信任 Nginx |
| Backend → Sandbox | Bearer Ephemeral Secret | sandbox-agent | 简单字符串比对，不涉及 JWT |

### 4.4 对接不同企业 IdP

只需修改配置，代码不变：

```yaml
# 企业微信
oauth:
  authorize_url: "https://open.weixin.qq.com/connect/oauth2/authorize"
  token_url: "https://qyapi.weixin.qq.com/cgi-bin/gettoken"
  userinfo_url: "https://qyapi.weixin.qq.com/cgi-bin/user/get"
  client_id: "你的应用ID"
  client_secret: "你的应用密钥"

# Keycloak（私有部署）
oauth:
  authorize_url: "https://idp.公司.com/realms/master/protocol/openid-connect/auth"
  token_url: "https://idp.公司.com/realms/master/protocol/openid-connect/token"
  userinfo_url: "https://idp.公司.com/realms/master/protocol/openid-connect/userinfo"
  client_id: "agent-platform"
  client_secret: "xxxx"
```

---

## 五、与沙箱方案的关联

本鉴权方案为沙箱设计文档（`docker-sandbox-design.md`）中的安全设计提供支撑。

**沙箱鉴权采用 Ephemeral Secret + NetworkPolicy，而非 JWT 透传**。理由：
- 沙箱是一对一信任关系（一个 Backend 对一个容器），简单 Secret 比 JWT 更合适
- Agent App 必须维护 thread_id → 容器地址的映射，多存一个 Secret 的边际成本为零
- JWT 解析库增加沙箱攻击面，时钟同步问题影响过期判断

完整的安全分层参见 `docker-sandbox-design.md` 第八章"纵深防御架构"：
1. **第 1 层 Nginx**：JWT 验证 + 速率限制
2. **第 2 层 Backend**：用户身份 + 权限 + STS 签发
3. **第 3 层 网络隔离**：沙箱在隔离网络，外部不可达
4. **第 4 层 Ephemeral Secret**：Bearer token 比对
5. **第 5 层 容器加固**：资源限制 + 非 root + 路径校验 + STS 限定

---

## 六、待细化

| # | 内容 | 阶段 |
|---|------|------|
| 1 | JWT secret 管理方案（K8s Secret / Vault） | 详细设计 |
| 2 | refresh_token 存储和刷新策略 | 详细设计 |
| 3 | 用户首次登录自动注册流程 | 详细设计 |
| 4 | 权限模型设计（角色 / 权限 / 资源） | 详细设计 |
| 5 | IdP 适配层抽象（统一不同 IdP 的差异） | 编码阶段 |
| 6 | 前端登录流程实现 | 编码阶段 |
| 7 | 后端 Auth 中间件实现 | 编码阶段 |
| 8 | sandbox-agent 鉴权中间件实现 | 编码阶段 |
