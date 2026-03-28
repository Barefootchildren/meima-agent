# 刘奇任务：复制 KiKKO Agent 架构到新餐厅

> 负责人：刘奇
> 目标：基于 KiKKO 架构，为新餐厅创建一个可用的 AI 电话 agent
> 预计周期：3-5 天（看菜单复杂度）

---

## 重要前提

**不能直接 copy paste！** KiKKO 的代码和菜单深度绑定，至少要改 15 个地方。
以下是完整的步骤清单。

---

## 新餐厅上线 Checklist

### Phase 1：准备工作（第 1 天）

- [ ] **1.1 收集餐厅信息**
  - 餐厅名称（英文）
  - 地址
  - 电话
  - 营业时间（具体到每天）
  - 时区
  - Tax rate
  - 菜单（需要 PDF 或图片，包含所有价格）
  - 需要哪些选项（比如 rice choice, spicy level）
  - 打印机信息（FeiE SN 或 PrintNode）
  - 老板电话（接收通知）
  - 老板是否有 Telegram

- [ ] **1.2 在 miaojieai.com 创建 Store**
  - 登录 miaojieai.com 后台
  - 创建新 Store → 拿到 `store_id`
  - 设置营业时间、税率、地址
  - 上传菜单（手动录入所有菜品）

- [ ] **1.3 购买 Twilio 号码**
  - 在 Twilio Console 买一个本地号码（选餐厅当地的区号）
  - 记录号码

---

### Phase 2：创建代码文件（第 2 天）

在 `retell/` 下创建新目录（例如 `retell/newrestaurant/`），包含以下文件：

#### 2.1 菜单文件：`newrestaurant_menu.py`
**参考：** `retell/kikko/kikko_sms_menu.py`

需要改的：
```python
MENU = [
    {"code": "C1", "name": "General Tso's Chicken", "price": 12.95, "category": "entree", "spicy": True},
    # ... 所有菜品
]

CHOICE_REQUIREMENTS = {
    # 哪些菜需要问选项
    "C1": [{"type": "rice", "options": ["White Rice", "Fried Rice"], "required": True}],
}
```

**关键规则：**
- 每个菜品必须有唯一 code
- price 必须和实际菜单一致（精确到分）
- spicy 标记要准确
- CHOICE_REQUIREMENTS 只写真正需要选的

#### 2.2 VOCAB 文件：`newrestaurant_vocab.py`
**参考：** `retell/kikko/kikko_fuzzy_vocab.py`

初始版本只需要：
- 菜品名的基本别名（不需要 STT 错误映射，那些是后期训练加的）
- item code 别名
- `_normalize_spoken_code` 函数可以直接复制

```python
MENU_ITEMS = {
    "general tsos chicken": ["general tso", "general chicken", "tso chicken", "c1"],
    # ... 所有菜品的基本别名
}
```

#### 2.3 服务器文件：`newrestaurant_server.py`
**参考：** `retell/kikko/kikko_sms_server.py`

**必须改的地方（搜索替换）：**

| 搜索 | 替换为 | 说明 |
|------|--------|------|
| `KiKKO Ramen & Poke` | 新餐厅名 | 所有出现的地方 |
| `a42b92cc-1096-4990-b06d-96bf0bc73e72` | 新 store_id | Store ID |
| `3050 Dowlen Rd Suite N, Beaumont TX 77706` | 新地址 | 地址 |
| `(409) 554-8015` | 新电话 | 电话 |
| `America/Chicago` | 新时区 | 时区 |
| `0.0825` | 新税率 | Tax rate |
| `kikko_sms_menu` | `newrestaurant_menu` | import |
| `kikko_fuzzy_vocab` | `newrestaurant_vocab` | import |
| `BOSS_PHONE` 的值 | 新老板电话 | 通知号码 |
| 营业时间 dict | 新营业时间 | `_is_open()` |

**必须删/改的地方：**
- `_parse_order_summary()` 里的 POKE BOWL 特殊处理 — 如果新餐厅没有 poke bowl 就删掉
- `parse_full_order` 端点 — 如果没有 poke bowl 就简化或删掉
- FeiE 打印模板 — header 改成新餐厅名
- SMS 模板 — 所有文字替换

**可以直接复制不改的：**
- Redis 缓存逻辑
- Post-call webhook 订单提交逻辑
- Telegram 通知逻辑
- 口语编号归一化器
- `deploy_safe.py`（改 SERVER URL）
- `check_agent.py`（改 SERVER/AGENT_ID/LLM_ID + 测试数据）

#### 2.4 Dockerfile
**参考：** `retell/kikko/Dockerfile.kikko_sms`

复制后改文件名引用。

---

### Phase 3：创建 Retell Agent（第 3 天）

#### 3.1 写 System Prompt
**参考：** `retell/kikko/kikko_llm_config_live.json` 里的 `general_prompt`

需要全部替换的：
- 餐厅名、地址、电话、营业时间
- REQUIRED CHOICES 列表（根据新菜单）
- AMBIGUOUS 歧义列表（同名不同价的菜）
- ITEM CODES 映射
- POKE BOWL 部分 — 如果没有就删掉
- LUNCH BENTO 部分 — 如果没有就删掉
- SPICY WARNING 列表

**不变的框架：**
- VOICE & STYLE 规则
- CALL FLOW 步骤
- ORDER FLOW 步骤
- TOOLS 使用规则
- LISTEN CAREFULLY / ORDER MEMORY

#### 3.2 创建 Retell LLM + Agent
```python
import requests

API_KEY = "$RETELL_API_KEY"
HEADERS = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}

# 1. 创建 LLM
llm = requests.post("https://api.retellai.com/create-retell-llm", headers=HEADERS, json={
    "model": "gpt-4.1",
    "model_temperature": 0,
    "start_speaker": "agent",
    "begin_message": "Hello! [餐厅名] speaking on a recorded line. How can I help you?",
    "general_prompt": "你写的 prompt",
    "general_tools": [...]  # 从 kikko_llm_config_live.json 复制 tools，改 URL
}).json()
print(f"LLM ID: {llm['llm_id']}")

# 2. 创建 Agent
agent = requests.post("https://api.retellai.com/create-agent", headers=HEADERS, json={
    "response_engine": {"type": "retell-llm", "llm_id": llm["llm_id"]},
    "agent_name": "[餐厅名] — AI Agent",
    "voice_id": "11labs-John",  # 或其他声音
    "language": "en-US",
    "responsiveness": 0.9,
    "enable_backchannel": True,
    "boosted_keywords": ["菜名1", "菜名2", ...],  # 常被听错的菜名
}).json()
print(f"Agent ID: {agent['agent_id']}")
```

#### 3.3 配置 Tools URL
7 个 tool 的 URL 都要改成新 Railway 服务的地址：
```
https://[新服务名]-production.up.railway.app/tools/resolve_menu_item
https://[新服务名]-production.up.railway.app/tools/validate_order
...
```

---

### Phase 4：部署到 Railway（第 3-4 天）

```bash
# 1. 在 Railway 创建新 Service（同一个 Project 下）
railway service create [新服务名]

# 2. 设置环境变量（20+ 个）
railway variables --set "RETELL_API_KEY=..."
railway variables --set "RETELL_AGENT_ID=新agent_id"
railway variables --set "STORE_ID=新store_id"
railway variables --set "TWILIO_ACCOUNT_SID=..."
railway variables --set "TWILIO_AUTH_TOKEN=..."
railway variables --set "TWILIO_FROM_NUMBER=新Twilio号码"
railway variables --set "REDIS_URL=..."
railway variables --set "API_EMAIL=..."
railway variables --set "API_PASSWORD=..."
railway variables --set "TELEGRAM_BOT_TOKEN=..."
railway variables --set "TELEGRAM_CHAT_ID=..."
railway variables --set "TESTING_BYPASS_HOURS=true"  # 初始测试用
# ... 其他变量参考 KiKKO 的 Railway 设置

# 3. 部署
railway up

# 4. 健康检查
curl https://[新服务名]-production.up.railway.app/health
```

---

### Phase 5：Twilio 配置（第 4 天）

1. **创建 SIP Trunk** — Retell 后台 "Phone Numbers" → 导入号码
2. **配置 Twilio Webhook** — 新号码的 Voice URL 指向新 Railway 服务：
   ```
   https://[新服务名]-production.up.railway.app/twilio/incoming
   ```
3. **配置 Fallback URL**：
   ```
   https://[新服务名]-production.up.railway.app/twilio/fallback
   ```

---

### Phase 6：测试 + 修复（第 4-5 天）

- [ ] 打电话测试每个菜品
- [ ] 测试订单提交到 miaojieai.com
- [ ] 测试 SMS 确认
- [ ] 测试 Telegram 通知
- [ ] 测试打印（如果有打印机）
- [ ] 跑 check_agent.py
- [ ] 非营业时间测试（应该播放语音留言）

---

## 能直接复用的代码（约 70%）

| 模块 | 可复用？ | 说明 |
|------|----------|------|
| Redis 缓存逻辑 | ✅ 直接用 | 不变 |
| Post-call webhook | ✅ 直接用 | 只改 store 相关变量 |
| Telegram 通知 | ✅ 直接用 | 只改餐厅名 |
| SMS 发送 | ✅ 直接用 | 只改模板文字 |
| 口语编号归一化器 | ✅ 直接用 | 通用 |
| validate_order 框架 | ✅ 大部分 | 改价格查找逻辑 |
| resolve_menu_item | ✅ 大部分 | 换 VOCAB 表 |
| parse_full_order | ⚠️ 需要大改 | Poke bowl 专用逻辑要改成新餐厅特色 |
| 打印模板 | ⚠️ 需要改 | Header + 格式 |
| check_agent.py | ⚠️ 需要大改 | 所有测试数据换成新菜单 |
| Prompt | ❌ 重写 | 菜单、规则、选项全部不同 |
| VOCAB 表 | ❌ 重建 | 新菜名、新别名 |
| Menu 数据 | ❌ 重建 | 完全不同 |

---

## 需要 Jade 提供的

1. 新餐厅的完整菜单（含价格）
2. miaojieai.com 新 Store 的 store_id
3. Twilio 新号码
4. 餐厅的营业时间
5. 老板联系方式（Telegram / 手机号）
6. 打印机信息（如果需要）

---

## 铁律

1. **先在 miaojieai.com 创建 Store + 录入菜单** 再写代码
2. **不要改 KiKKO 的任何文件** — 创建新目录新文件
3. **不要共用 KiKKO 的 Railway Service** — 创建独立 Service
4. **菜单价格必须和实际菜单 100% 一致** — 错一分都不行
5. **VOCAB 初始版本只写基本别名** — STT 错误后期训练时加
6. **上线前必须跑完整测试** — 用 check_agent.py 改版
