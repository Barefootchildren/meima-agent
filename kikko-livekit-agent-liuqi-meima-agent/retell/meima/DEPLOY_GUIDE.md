# 美马餐厅 Agent 部署指南

## 前置准备

确保你已经安装：
- Railway CLI (`npm install -g @railway/cli`)
- 已登录 Railway 账号 (`railway login`)

---

## 步骤 1: 创建 Railway Service

1. 访问 https://railway.app/dashboard
2. 选择项目：`crazy-seafood-retell-webhook`
3. 点击 "New Service" → "Empty Service"
4. 命名为：`meima-sms-server`

---

## 步骤 2: 设置环境变量

在 Railway 服务设置中添加以下环境变量：

```bash
# 基础配置
API_BASE_URL=https://www.miaojieai.com
API_EMAIL= # 你的美马餐厅后台邮箱
API_PASSWORD= # 你的美马餐厅后台密码
STORE_ID= # 美马餐厅在后台的 Store ID
SERVER_PUBLIC_URL=https://meima-sms-server-production.up.railway.app

# Twilio (SMS 通知)
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_FROM_NUMBER=

# Retell
RETELL_API_KEY=
RETELL_AGENT_ID= # 创建后填写
RETELL_CLOSED_AGENT_ID= # 创建后填写
TWILIO_MEIMA_NUMBER=

# 通知
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
BOSS_PHONE=

# 打印
PRINT_MODE=local
FEIE_USER=
FEIE_UKEY=
FEIE_SN=

# 支付
STRIPE_WEBHOOK_SECRET=

# Redis
REDIS_URL=redis://default:xxx@xxx.railway.app:xxx

# Claude
ANTHROPIC_API_KEY=
```

---

## 步骤 3: 部署到 Railway

在项目根目录执行：

```bash
# 1. 链接到 Railway 项目
cd c:\Users\Administrator\Desktop\kikko-livekit-agent-liuqi-meima-agent\kikko-livekit-agent-liuqi-meima-agent
railway link

# 2. 选择服务：meima-sms-server

# 3. 部署
railway up
```

---

## 步骤 4: Health Check

部署完成后，访问：
```
https://meima-sms-server-production.up.railway.app/health
```

应该返回：
```json
{
  "status": "ok",
  "store": "Meima Restaurant",
  "redis": true,
  "claude": true
}
```

---

## 步骤 5: 创建 Retell LLM + Agent

### 5.1 创建 LLM

1. 访问 https://app.retellai.com
2. 进入 "LLMs" → "Create LLM"
3. 配置：
   - **Name**: `Meima LLM`
   - **LLM Model**: `gpt-4o-mini` (或你的选择)
   - **System Prompt**: 复制 `retell/meima/meima_llm_config.json` 中的 `general_prompt`
   - **Tools**: 复制 `retell/meima/meima_llm_config.json` 中的 `tools` 配置

### 5.2 创建 Agent

1. 进入 "Agents" → "Create Agent"
2. 配置：
   - **Name**: `Meima Agent`
   - **LLM**: 选择刚才创建的 `Meima LLM`
   - **Voice**: 选择合适的女声
   - **Begin Message**: 
     ```
     Hi, this is Meima Restaurant. How can I help you?
     ```
   - **Wait For Voice**: 500ms

3. 保存后获取 `RETELL_AGENT_ID`，更新到 Railway 环境变量

### 5.3 创建 Closed Agent (可选)

如果需要非营业时间的 Agent，重复上述步骤，使用不同的 System Prompt。

---

## 步骤 6: Web Call 测试

1. 在 Retell 后台找到美马 Agent
2. 点击 "Test" → "Web Call"
3. 测试场景：
   - 点一个菜
   - 用 item code 点单
   - 问营业时间
   - 转经理

---

## 部署检查清单

- [ ] Railway Service 创建成功
- [ ] 所有环境变量已设置
- [ ] 部署成功
- [ ] Health check 通过
- [ ] Retell LLM 创建
- [ ] Retell Agent 创建
- [ ] Web Call 测试通过

---

## 常见问题

### 部署失败
- 检查 Railway 日志
- 确认所有依赖在 Dockerfile 中

### Health check 失败
- 检查 Redis 连接
- 检查 ANTHROPIC_API_KEY

### Retell 无法调用工具
- 确认工具 URL 正确指向美马服务器
- 检查 CORS 配置
